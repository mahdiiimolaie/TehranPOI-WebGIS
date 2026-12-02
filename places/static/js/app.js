(() => {
  'use strict';

  document.querySelectorAll('[data-bs-toggle="tooltip"]').forEach((el) => {
    bootstrap.Tooltip.getOrCreateInstance(el);
  });

  document.querySelectorAll('.toast').forEach((el) => {
    bootstrap.Toast.getOrCreateInstance(el).show();
  });

  document.querySelectorAll('[data-password-toggle]').forEach((button) => {
    button.addEventListener('click', () => {
      const target = document.getElementById(button.dataset.passwordToggle);
      if (!target) return;
      const show = target.type === 'password';
      target.type = show ? 'text' : 'password';
      button.innerHTML = `<i class="bi ${show ? 'bi-eye-slash' : 'bi-eye'}"></i>`;
      button.setAttribute('aria-label', show ? 'پنهان کردن رمز' : 'نمایش رمز');
    });
  });

  document.querySelectorAll('.needs-validation').forEach((form) => {
    form.addEventListener('submit', (event) => {
      if (!form.checkValidity()) {
        event.preventDefault();
        event.stopPropagation();
      }
      form.classList.add('was-validated');
    });
  });

  const grid = document.querySelector('[data-place-grid]');
  document.querySelectorAll('[data-view-mode]').forEach((button) => {
    button.addEventListener('click', () => {
      if (!grid) return;
      const mode = button.dataset.viewMode;
      grid.classList.toggle('place-list-mode', mode === 'list');
      document.querySelectorAll('[data-view-mode]').forEach((item) => item.classList.toggle('active', item === button));
      try { localStorage.setItem('sepehran-place-view', mode); } catch (_) {}
    });
  });

  if (grid) {
    let saved = 'grid';
    try { saved = localStorage.getItem('sepehran-place-view') || 'grid'; } catch (_) {}
    document.querySelector(`[data-view-mode="${saved}"]`)?.click();
  }

  document.querySelectorAll('[data-image-input]').forEach((input) => {
    input.addEventListener('change', () => {
      const preview = document.querySelector(input.dataset.imageInput);
      const file = input.files?.[0];
      if (!preview || !file) return;
      const reader = new FileReader();
      reader.onload = (event) => {
        preview.innerHTML = `<img src="${event.target.result}" alt="پیش‌نمایش تصویر">`;
      };
      reader.readAsDataURL(file);
    });
  });



  function googleMapsRouteUrl(originLat, originLng, destinationLat, destinationLng) {
    const params = new URLSearchParams({
      api: '1',
      origin: `${originLat},${originLng}`,
      destination: `${destinationLat},${destinationLng}`,
      travelmode: 'driving'
    });
    return `https://www.google.com/maps/dir/?${params.toString()}`;
  }

  function openGoogleRoute(destinationLat, destinationLng) {
    const lat = Number(destinationLat);
    const lng = Number(destinationLng);

    if (!Number.isFinite(lat) || !Number.isFinite(lng)) {
      window.alert('مختصات مقصد معتبر نیست.');
      return;
    }

    // Open synchronously so browsers do not block the new tab while we wait
    // for the asynchronous Geolocation result.
    const routeTab = window.open('about:blank', '_blank');
    if (routeTab) routeTab.opener = null;

    if (!navigator.geolocation) {
      routeTab?.close();
      window.alert('مرورگر شما قابلیت دریافت موقعیت مکانی را ندارد.');
      return;
    }

    navigator.geolocation.getCurrentPosition((position) => {
      const url = googleMapsRouteUrl(
        position.coords.latitude,
        position.coords.longitude,
        lat,
        lng
      );

      if (routeTab) {
        routeTab.location.replace(url);
      } else {
        window.open(url, '_blank', 'noopener');
      }
    }, (error) => {
      routeTab?.close();
      const messages = {
        1: 'برای مسیریابی، دسترسی Location را در مرورگر فعال کنید.',
        2: 'موقعیت فعلی دستگاه در دسترس نیست.',
        3: 'دریافت موقعیت فعلی بیش از حد طول کشید.'
      };
      window.alert(messages[error.code] || 'دریافت موقعیت فعلی ناموفق بود.');
    }, {
      enableHighAccuracy: true,
      timeout: 15000,
      maximumAge: 60000
    });
  }

  window.SepehranRoutes = {
    openGoogleRoute,
    googleMapsRouteUrl
  };

  document.addEventListener('click', (event) => {
    const button = event.target.closest('[data-google-route]');
    if (!button) return;
    event.preventDefault();
    openGoogleRoute(button.dataset.lat, button.dataset.lng);
  });

  const navbar = document.querySelector('.app-navbar-wrap');
  if (navbar) {
    const updateNavbar = () => navbar.classList.toggle('is-scrolled', window.scrollY > 10);
    updateNavbar();
    window.addEventListener('scroll', updateNavbar, {passive: true});
  }
})();

// Form editor navigation uses Bootstrap's Tab API so the active pill and pane
// always stay synchronized.
document.querySelectorAll('[data-editor-go]').forEach((button) => {
  button.addEventListener('click', () => {
    const trigger = document.querySelector(button.dataset.editorGo);
    if (trigger) bootstrap.Tab.getOrCreateInstance(trigger).show();
  });
});
