(() => {
  if (location.origin !== 'https://poca-render-test.onrender.com') return;
  const supported = new Set(['pdf','xlsx']);
  let busy = false;
  const reportURL = (raw) => {
    const url = new URL(raw, location.href);
    return url.origin === location.origin && (supported.has(url.searchParams.get('format')) || /^\/registers\/[^/]+\/export\/$/.test(url.pathname));
  };
  async function download(url, method = 'GET', data = null) {
    if (busy) { alert('A report is already being prepared.'); return; }
    busy = true;
    try {
      const response = await fetch(url, {method, body:data, credentials:'same-origin', redirect:'error', cache:'no-store'});
      const mime = (response.headers.get('Content-Type') || '').split(';')[0].trim().toLowerCase();
      const disposition = response.headers.get('Content-Disposition') || '';
      const extension = mime === 'application/pdf' ? 'pdf' : mime === 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' ? 'xlsx' : '';
      if (!response.ok || !extension || !/attachment/i.test(disposition)) throw new Error('Report unavailable. Please check your session.');
      if (Number(response.headers.get('Content-Length')) > 20000000) throw new Error('Report exceeds the app limit of 20 MB. Use the website.');
      const blob = await response.blob();
      if (blob.size > 20000000) throw new Error('Report exceeds the app limit of 20 MB. Use the website.');
      const name = (disposition.match(/filename="([^"\r\n]+)"/i) || [])[1] || `POCA-report.${extension}`;
      const encoded = await new Promise((resolve,reject) => { const reader = new FileReader(); reader.onload = () => resolve(String(reader.result).split(',')[1]); reader.onerror = reject; reader.readAsDataURL(blob); });
      if (!window.flutter_inappwebview?.callHandler) throw new Error('App file service is not ready. Try again.');
      await window.flutter_inappwebview.callHandler('savePocaReport',name,mime,encoded);
    } catch (err) { alert(err.message || 'Unable to export report.'); }
    finally { busy = false; }
  }
  document.addEventListener('click', event => {
    const link = event.target.closest?.('a[href]');
    if (!link || !reportURL(link.href)) return;
    event.preventDefault(); download(link.href);
  }, true);
  function intercept(form) {
    const url = new URL(form.action, location.href);
    if (!reportURL(url.href)) return false;
    const data = new FormData(form);
    if (form.method.toUpperCase() === 'POST') download(url.href, 'POST', data);
    else { for (const [k,v] of data.entries()) url.searchParams.set(k,String(v)); download(url.href); }
    return true;
  }
  const submit = HTMLFormElement.prototype.submit;
  HTMLFormElement.prototype.submit = function () { if (!intercept(this)) submit.call(this); };
  document.addEventListener('submit', event => { if (intercept(event.target)) event.preventDefault(); }, true);
})();
