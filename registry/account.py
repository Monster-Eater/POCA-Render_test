"""Self-service account preferences, never accepting a target user ID."""
from io import BytesIO
import warnings

from django import forms
from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import redirect
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST, require_safe, require_http_methods
from PIL import Image, ImageOps, UnidentifiedImageError

from .models import AccountSettings
from .views import access, render_page

MAX_UPLOAD = 5 * 1024 * 1024
MAX_PIXELS = 16_000_000


def normalize_photo(upload):
    if upload.size > MAX_UPLOAD:
        raise forms.ValidationError('Choose an image smaller than 5 MB.')
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(upload) as im:
                if im.format not in ('JPEG', 'PNG', 'WEBP'):
                    raise forms.ValidationError('Choose a JPEG, PNG or WebP image.')
                if im.width * im.height > MAX_PIXELS:
                    raise forms.ValidationError('Image dimensions are too large. Choose a smaller photo.')
                im = ImageOps.exif_transpose(im)
                im.thumbnail((512, 512), Image.Resampling.LANCZOS)
                im = im.convert('RGBA')
                background = Image.new('RGB', im.size, 'white')
                background.paste(im, mask=im.getchannel('A'))
                out = BytesIO()
                background.save(out, format='JPEG', quality=85, optimize=True)
                return out.getvalue()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise forms.ValidationError('This file is not a valid supported image.') from exc


class PhotoForm(forms.Form):
    photo = forms.FileField(label='Choose profile picture', widget=forms.ClearableFileInput(attrs={'accept': 'image/jpeg,image/png,image/webp'}))

    def clean_photo(self):
        return normalize_photo(self.cleaned_data['photo'])


def preferences_context(request):
    preferences = None
    if request.user.is_authenticated:
        preferences = AccountSettings.objects.filter(user=request.user).values('theme', 'photo_updated_at').first()
    return {'account_theme': (preferences or {}).get('theme', 'dark'),
            'account_photo_updated': (preferences or {}).get('photo_updated_at')}


@login_required
@never_cache
@require_http_methods(['GET', 'POST'])
def profile(request):
    access(request)
    photo_form = PhotoForm()
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'remove':
            AccountSettings.objects.filter(user=request.user).update(photo=None, photo_updated_at=None)
            messages.success(request, 'Profile picture removed.')
            return redirect('profile')
        if action != 'upload':
            return HttpResponse('Invalid action.', status=400)
        photo_form = PhotoForm(request.POST, request.FILES)
        if photo_form.is_valid():
            AccountSettings.objects.update_or_create(user=request.user, defaults={
                'photo': photo_form.cleaned_data['photo'], 'photo_updated_at': timezone.now(),
            })
            messages.success(request, 'Profile picture updated.')
            return redirect('profile')
    return render_page(request, 'profile.html', page='profile', photo_form=photo_form)


@login_required
@never_cache
@require_http_methods(['GET', 'POST'])
def password(request):
    access(request)
    form = PasswordChangeForm(request.user, request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        update_session_auth_hash(request, user)
        messages.success(request, 'Password changed successfully.')
        return redirect('profile')
    return render_page(request, 'account_password.html', page='profile', form=form)


@login_required
@never_cache
@require_safe
def photo(request):
    access(request)
    data = AccountSettings.objects.filter(user=request.user).values_list('photo', flat=True).first()
    if not data:
        raise Http404
    response = HttpResponse(bytes(data), content_type='image/jpeg')
    response['X-Content-Type-Options'] = 'nosniff'
    response['Content-Disposition'] = 'inline; filename="profile.jpg"'
    return response


@login_required
@never_cache
@require_POST
def theme(request):
    access(request)
    value = request.POST.get('theme')
    if value not in AccountSettings.Theme.values:
        return JsonResponse({'error': 'Invalid theme.'}, status=400)
    AccountSettings.objects.update_or_create(user=request.user, defaults={'theme': value})
    if request.headers.get('Accept') == 'application/json':
        return JsonResponse({'theme': value})
    return redirect('profile')
