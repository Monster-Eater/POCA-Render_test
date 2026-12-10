from io import BytesIO
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, Client
from django.urls import reverse
from PIL import Image
from .models import AccountSettings, Profile


class AccountTests(TestCase):
    def setUp(self):
        U = get_user_model()
        self.user = U.objects.create_user('account-test', password='Old-test-password-25!')
        Profile.objects.create(user=self.user, role=Profile.Role.CIRCLE, circle='ACC')
        self.admin = U.objects.create_superuser('admin-test', password='Old-test-password-25!')
        self.client.force_login(self.user)

    def image(self):
        buffer = BytesIO()
        Image.new('RGB', (700, 600), 'blue').save(buffer, format='PNG')
        return SimpleUploadedFile('photo.png', buffer.getvalue(), content_type='image/png')

    def test_theme_is_per_user(self):
        url = reverse('account_theme')
        self.assertEqual(self.client.get(url).status_code, 405)
        self.assertEqual(self.client.post(url, {'theme': 'invalid'}).status_code, 400)
        self.assertEqual(self.client.post(url, {'theme': 'slate'}, HTTP_ACCEPT='application/json').json(), {'theme': 'slate'})
        self.assertContains(self.client.get(reverse('profile')), 'data-theme="slate"')
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse('profile')), 'data-theme="dark"')
        self.assertEqual(self.client.post(url, {'theme': 'light', 'user': self.user.pk}, HTTP_ACCEPT='application/json').status_code, 200)
        self.assertEqual(AccountSettings.objects.get(user=self.user).theme, 'slate')
        self.assertEqual(AccountSettings.objects.get(user=self.admin).theme, 'light')

    def test_picture_upload_and_remove(self):
        url = reverse('profile')
        photo_url = reverse('account_photo')
        self.assertEqual(self.client.get(photo_url).status_code, 404)
        self.assertEqual(self.client.post(url, {'action': 'upload', 'photo': self.image()}).status_code, 302)
        response = self.client.get(photo_url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'image/jpeg')
        self.assertIn('no-store', response['Cache-Control'])
        with Image.open(BytesIO(response.content)) as img:
            self.assertEqual(img.format, 'JPEG')
            self.assertLessEqual(max(img.size), 512)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(photo_url).status_code, 404)
        self.client.force_login(self.user)
        self.assertEqual(self.client.post(url, {'action': 'remove'}).status_code, 302)
        self.assertEqual(self.client.get(photo_url).status_code, 404)

    def test_invalid_upload(self):
        response = self.client.post(reverse('profile'), {'action': 'upload', 'photo': SimpleUploadedFile('fake.png', b'not an image', content_type='image/png')})
        self.assertContains(response, 'not a valid supported image')
        self.assertFalse(AccountSettings.objects.filter(user=self.user).exists())

    def test_password_change(self):
        url = reverse('account_password')
        data = {'old_password': 'wrong', 'new_password1': 'New-test-password-37!', 'new_password2': 'New-test-password-37!'}
        self.assertEqual(self.client.post(url, data).status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('Old-test-password-25!'))
        data['old_password'] = 'Old-test-password-25!'
        self.assertRedirects(self.client.post(url, data), reverse('profile'))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('New-test-password-37!'))
        self.assertEqual(self.client.get(reverse('profile')).status_code, 200)
        self.assertFalse(self.client.login(username=self.user.username, password='Old-test-password-25!'))
        self.assertTrue(self.client.login(username=self.user.username, password='New-test-password-37!'))

    def test_anonymous_and_csrf(self):
        guest = Client()
        self.assertEqual(guest.get(reverse('profile')).status_code, 302)
        self.assertEqual(guest.get(reverse('account_photo')).status_code, 302)
        checked = Client(enforce_csrf_checks=True)
        checked.force_login(self.user)
        self.assertEqual(checked.post(reverse('account_theme'), {'theme': 'light'}).status_code, 403)
