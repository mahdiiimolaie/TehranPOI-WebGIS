(() => {
  'use strict';

  const config = window.SEPEHRAN_MAP || {};

  const workspace = document.querySelector('.map-workspace');
  const loading = document.getElementById('map-loading');
  const resultList = document.getElementById('result-list');
  const featureCount = document.getElementById('map-feature-count');
  const searchInput = document.getElementById('map-search-input');
  const suggestionsBox = document.getElementById('map-search-suggestions');
  const categorySelect = document.getElementById('map-category');
  const districtSelect = document.getElementById('map-district');
  const ratingSelect = document.getElementById('map-rating');
  const routeStatus = document.getElementById('route-status');

  const panelElement = document.getElementById('mapPanel');
  const placeDetailElement = document.getElementById('placeDetailPanel');
  const placeDetailContent = document.getElementById('place-detail-content');
  const placeDetailTitle = document.getElementById('placeDetailTitle');
  const placeDetailCategory = document.getElementById('place-detail-category');

  if (!workspace || !panelElement || !placeDetailElement || !placeDetailContent) {
    console.error('Sepehran map initialization failed: required map elements are missing.');
    return;
  }

  if (typeof L === 'undefined') {
    console.error('Sepehran map initialization failed: Leaflet is not loaded.');
    return;
  }

  if (typeof bootstrap === 'undefined' || !bootstrap.Offcanvas) {
    console.error('Sepehran map initialization failed: Bootstrap Offcanvas is not loaded.');
    return;
  }

  const panel = bootstrap.Offcanvas.getOrCreateInstance(panelElement);
  const placeDetailPanel = bootstrap.Offcanvas.getOrCreateInstance(placeDetailElement);

  const INITIAL_CENTER = [35.7592, 51.3890];
  const INITIAL_ZOOM = 11;

  const map = L.map('main-map', {
    zoomControl: false,
    preferCanvas: true,
    attributionControl: true
  }).setView(INITIAL_CENTER, INITIAL_ZOOM);

  // Expose the map instance for diagnostics and manual tests.
  window.leafletMap = map;

  L.control.zoom({position: 'bottomleft'}).addTo(map);
  L.control.scale({position: 'bottomright', imperial: false}).addTo(map);

  map.createPane('districtPane');
  map.getPane('districtPane').style.zIndex = 330;

  map.createPane('districtBoundaryPane');
  map.getPane('districtBoundaryPane').style.zIndex = 360;

  // Dynamic frontend accessibility analysis is rendered below boundaries and markers.
  map.createPane('accessibilityPane');
  map.getPane('accessibilityPane').style.zIndex = 345;

  map.createPane('routePane');
  map.getPane('routePane').style.zIndex = 460;

  L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 19,
    attribution: '© OpenStreetMap contributors',
    crossOrigin: true
  }).addTo(map);

  let optionalPlaceWms = null;
  if (config.geoserverWmsUrl && config.geoserverLayer) {
    try {
      optionalPlaceWms = L.tileLayer.wms(config.geoserverWmsUrl, {
        layers: config.geoserverLayer,
        format: 'image/png',
        transparent: true,
        version: '1.1.0',
        tiled: true,
        crossOrigin: true,
        opacity: 0.7
      });
    } catch (error) {
      console.warn('GeoServer WMS layer skipped:', error);
    }
  }

  const categoryColors = {
    PARK: '#249771',
    FOREST: '#0f5138',
    RECREATIONAL: '#d4574f',
    AMUSEMENT: '#e99a3b',
    OTHER: '#6d7890'
  };

  const categoryIcons = {
    PARK: 'bi-tree-fill',
    FOREST: 'bi-tree',
    RECREATIONAL: 'bi-stars',
    AMUSEMENT: 'bi-ticket-perforated-fill',
    OTHER: 'bi-building'
  };

  const faNumber = new Intl.NumberFormat('fa-IR');

  const escapeHtml = (value) => String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#039;');

  const safeUrl = (value) => {
    if (!value) return '';
    try {
      const url = new URL(String(value), window.location.origin);
      return ['http:', 'https:'].includes(url.protocol) ? url.href : '';
    } catch (_) {
      return '';
    }
  };

  const ratingLabel = (properties) => properties.rating_avg == null
    ? 'امتیازی ثبت نشده'
    : `${properties.rating_avg} از ۵ · ${faNumber.format(properties.rating_count || 0)} رأی`;

  const formatPrice = (value) => {
    const price = Number(value);
    if (!Number.isFinite(price) || price <= 0) return 'رایگان / نامشخص';
    return `${faNumber.format(price)} تومان`;
  };

  const setLoading = (show) => loading?.classList.toggle('show', Boolean(show));

  const markerIcon = (feature, selected = false) => {
    const category = feature.properties.category || 'OTHER';
    const color = categoryColors[category] || categoryColors.OTHER;
    const icon = categoryIcons[category] || categoryIcons.OTHER;

    return L.divIcon({
      className: `place-marker-wrap${selected ? ' selected' : ''}`,
      html: `<span class="place-marker" style="background:${color};color:${color}"><i class="bi ${icon}" style="color:#fff"></i></span>`,
      iconSize: [34, 34],
      iconAnchor: [17, 29]
    });
  };

  let selectedPlaceId = config.routeToId || config.initialPlaceId || '';
  let searchQuery = '';
  let latestFeatures = [];
  let selectedMarker = null;
  let currentDetailFeature = null;
  let detailRequestSerial = 0;
  let routeStarted = false;
  let routeLayer = null;
  let userLocationLayer = null;
  let userAccuracyLayer = null;
  let destinationLayer = null;
  const routeClearBtn = document.getElementById('route-clear-btn');
  const routeStatusContent = document.getElementById('route-status-content');
  let districtWmsLayer = null;
  let districtBoundaryLayer = null;
  let districtBoundaryLoaded = false;
  let districtStatsPromise = null;
  let districtStatsIndex = new Map();
  let selectedDistrictLayer = null;

  // Frontend distance-decay accessibility analysis.
  // Turf hexGrid expects the cell DIAMETER, not the hexagon side length.
  // A 1.2 km diameter keeps the browser workload reasonable for Tehran.
  const ACCESS_CELL_DIAMETER_KM = 1.2;
  const ACCESS_RADIUS_KM = 1.5;
  const ACCESS_REFRESH_MS = 60000;
  const ACCESS_BATCH_SIZE = 150;
  const accessibilityRenderer = L.canvas({padding: 0.5});
  let accessibilityLayer = null;
  let accessibilityBoundaryData = null;
  let accessibilityRefreshTimer = null;
  let accessibilityRefreshPromise = null;

  let addMode = false;

  function isOffcanvasOpen(element) {
    return element.classList.contains('show') || element.classList.contains('showing');
  }

  function waitForOffcanvasHidden(instance, element) {
    return new Promise((resolve) => {
      if (!isOffcanvasOpen(element)) {
        resolve();
        return;
      }

      let finished = false;
      const done = () => {
        if (finished) return;
        finished = true;
        resolve();
      };

      element.addEventListener('hidden.bs.offcanvas', done, {once: true});
      instance.hide();
      window.setTimeout(done, 500);
    });
  }

  function setPanelLayout(mode = '') {
    document.body.classList.toggle('map-panel-open', mode === 'main');
    document.body.classList.toggle('place-detail-panel-open', mode === 'detail');

    window.setTimeout(() => {
      map.invalidateSize();
    }, 320);
  }

  async function openMainPanel(name) {
    activatePane(name);

    if (isOffcanvasOpen(placeDetailElement)) {
      await waitForOffcanvasHidden(placeDetailPanel, placeDetailElement);
    }

    if (!isOffcanvasOpen(panelElement)) {
      panel.show();
    }
  }

  async function closePlaceDetail({clearSelection = true} = {}) {
    detailRequestSerial += 1;
    currentDetailFeature = null;

    if (isOffcanvasOpen(placeDetailElement)) {
      await waitForOffcanvasHidden(placeDetailPanel, placeDetailElement);
    }

    if (clearSelection) clearSelectedMarker();
  }

  async function closeMainPanel() {
    if (isOffcanvasOpen(panelElement)) {
      await waitForOffcanvasHidden(panel, panelElement);
    }
  }

  async function closeAllPanels({clearSelection = true} = {}) {
    detailRequestSerial += 1;
    currentDetailFeature = null;

    await Promise.all([
      waitForOffcanvasHidden(panel, panelElement),
      waitForOffcanvasHidden(placeDetailPanel, placeDetailElement)
    ]);

    if (clearSelection) clearSelectedMarker();
  }

  const placeLayer = L.geoJSON(null, {
    pointToLayer: (feature, latlng) => L.marker(latlng, {icon: markerIcon(feature)}),
    onEachFeature: (feature, marker) => {
      marker.on('click', () => {
        selectMarker(marker);
        showPlaceDetail(feature);
      });
    }
  }).addTo(map);

  function currentUrl() {
    const params = new URLSearchParams();

    if (selectedPlaceId) {
      params.set('place', selectedPlaceId);
    } else {
      if (searchQuery) params.set('q', searchQuery);
      if (categorySelect?.value) params.set('category', categorySelect.value);
      if (districtSelect?.value) params.set('district', districtSelect.value);
      if (ratingSelect?.value) params.set('rating', ratingSelect.value);
    }

    return `${config.placesUrl}${params.toString() ? `?${params}` : ''}`;
  }

  function selectMarker(marker) {
    if (selectedMarker?.feature) {
      selectedMarker.setIcon(markerIcon(selectedMarker.feature, false));
    }

    selectedMarker = marker;

    if (selectedMarker?.feature) {
      selectedMarker.setIcon(markerIcon(selectedMarker.feature, true));
    }
  }

  function clearSelectedMarker() {
    if (selectedMarker?.feature) {
      selectedMarker.setIcon(markerIcon(selectedMarker.feature, false));
    }
    selectedMarker = null;
  }

  function findMarkerById(id) {
    let found = null;

    placeLayer.eachLayer((layer) => {
      if (String(layer.feature?.properties?.id) === String(id)) {
        found = layer;
      }
    });

    return found;
  }

  function detailApiUrl(placeId) {
    const template = String(config.placeDetailUrlTemplate || '');
    if (!template) return '';

    if (template.includes('/0/')) {
      return template.replace('/0/', `/${encodeURIComponent(placeId)}/`);
    }

    return template.replace('0', encodeURIComponent(placeId));
  }

  function renderDetailLoading(feature) {
    const properties = feature.properties || {};
    const imageUrl = safeUrl(properties.image_url);

    placeDetailTitle.textContent = properties.title || 'جزئیات مکان';
    placeDetailCategory.textContent = properties.category_display || 'مکان';

    placeDetailContent.innerHTML = `
      <div class="place-detail-shell">
        <div class="place-detail-cover">
          ${imageUrl
            ? `<img src="${escapeHtml(imageUrl)}" alt="${escapeHtml(properties.title || 'تصویر مکان')}">`
            : '<div class="place-detail-cover-placeholder"><i class="bi bi-image"></i></div>'}
          <span class="place-detail-rating"><i class="bi bi-star-fill"></i>${escapeHtml(ratingLabel(properties))}</span>
        </div>
        <div class="place-detail-loading">
          <div>
            <span class="spinner-border spinner-border-sm text-success" aria-hidden="true"></span>
            <p class="mt-2 mb-0">در حال دریافت اطلاعات کامل مکان...</p>
          </div>
        </div>
      </div>
    `;
  }

  function parseDetailPage(html) {
    if (!html) return {phone: '', priceText: '', comments: []};

    try {
      const documentNode = new DOMParser().parseFromString(html, 'text/html');
      const facts = {};

      documentNode.querySelectorAll('.detail-info-item').forEach((item) => {
        const label = item.querySelector('small')?.textContent?.trim() || '';
        const value = item.querySelector('strong')?.textContent?.trim() || '';
        if (label) facts[label] = value;
      });

      const comments = [...documentNode.querySelectorAll('.comment-item-modern')]
        .slice(0, 3)
        .map((item) => ({
          name: item.querySelector('.comment-head strong')?.textContent?.trim() || 'کاربر',
          time: cleanCommentDate(
            item.querySelector('.comment-head time')?.textContent?.trim() || ''
          ),
          text: item.querySelector('p')?.textContent?.trim() || ''
        }))
        .filter((comment) => comment.text);

      return {
        phone: facts['تلفن'] || '',
        priceText: facts['هزینه'] || '',
        comments
      };
    } catch (error) {
      console.warn('Place detail HTML parsing failed:', error);
      return {phone: '', priceText: '', comments: []};
    }
  }

  async function fetchPlaceExtraData(feature) {
    const properties = feature.properties || {};
    const apiUrl = detailApiUrl(properties.id);
    const detailPageUrl = safeUrl(properties.detail_url);

    const [apiResult, pageResult] = await Promise.allSettled([
      apiUrl
        ? fetch(apiUrl, {headers: {'X-Requested-With': 'XMLHttpRequest'}}).then(async (response) => {
            const data = await response.json();
            if (!response.ok) throw new Error(data.error || 'دریافت جزئیات مکان ناموفق بود.');
            return data;
          })
        : Promise.resolve({}),
      detailPageUrl
        ? fetch(detailPageUrl, {headers: {'X-Requested-With': 'XMLHttpRequest'}}).then((response) => {
            if (!response.ok) throw new Error('دریافت نظرات مکان ناموفق بود.');
            return response.text();
          })
        : Promise.resolve('')
    ]);

    const apiData = apiResult.status === 'fulfilled' ? apiResult.value : {};
    const pageData = pageResult.status === 'fulfilled' ? parseDetailPage(pageResult.value) : {phone: '', priceText: '', comments: []};

    return {
      ...properties,
      ...apiData,
      image_url: properties.image_url || apiData.image_url || '',
      category_display: properties.category_display || apiData.category || 'مکان',
      status_display: apiData.status || properties.status_display || 'نامشخص',
      description: apiData.description || properties.description || '',
      phone: apiData.phone || pageData.phone || '',
      priceText: pageData.priceText || formatPrice(properties.price),
      comments: pageData.comments,
      detail_url: properties.detail_url || apiData.detail_url || '',
      edit_url: properties.edit_url || '',
      route_url: properties.route_url || ''
    };
  }

  function renderComments(comments) {
    if (!comments.length) {
      return '<div class="place-detail-empty"><i class="bi bi-chat-square-text"></i><div class="mt-1">هنوز نظر تأییدشده‌ای برای این مکان نمایش داده نشده است.</div></div>';
    }

    return comments.map((comment) => `
      <article class="place-detail-comment">
        <div class="place-detail-comment-head">
          <strong>${escapeHtml(comment.name)}</strong>
          <time>${escapeHtml(comment.time)}</time>
        </div>
        <p>${escapeHtml(comment.text)}</p>
      </article>
    `).join('');
  }

  function cleanCommentDate(value) {
    if (!value) return '';

    const date = new Date(value);

    if (!Number.isNaN(date.getTime())) {
      return date.toLocaleDateString('fa-IR');
    }

    // اگر تاریخ فارسی از قبل آمده باشد
    return value
      .replace(/\s*[-–]\s*\d{1,2}:\d{2}.*/, '')
      .trim();
  }

  function renderPlaceDetail(data, feature) {
    const category = feature.properties?.category || 'OTHER';
    const categoryColor = categoryColors[category] || categoryColors.OTHER;
    const imageUrl = safeUrl(data.image_url);
    const detailUrl = safeUrl(data.detail_url);
    const editUrl = safeUrl(data.edit_url);
    const latitude = Number(data.latitude ?? feature.geometry?.coordinates?.[1]);
    const longitude = Number(data.longitude ?? feature.geometry?.coordinates?.[0]);
    const coordinates = Number.isFinite(latitude) && Number.isFinite(longitude)
      ? `${latitude.toFixed(5)}, ${longitude.toFixed(5)}`
      : 'ثبت نشده';

    placeDetailTitle.textContent = data.title || 'جزئیات مکان';
    placeDetailCategory.textContent = '';
    placeDetailCategory.style.display = 'none';

    const actions = [
      '<button class="btn btn-primary" type="button" id="place-detail-route"><i class="bi bi-sign-turn-right-fill"></i> مسیریابی</button>'
    ];

    if (detailUrl) {
      actions.push(`<a class="btn btn-soft" href="${escapeHtml(detailUrl)}"><i class="bi bi-card-text"></i> جزئیات کامل</a>`);
    }

    if (config.isAdmin && editUrl) {
      actions.push(`<a class="btn btn-outline-primary" href="${escapeHtml(editUrl)}"><i class="bi bi-pencil-square"></i> ویرایش مکان</a>`);
    }

    placeDetailContent.innerHTML = `
      <div class="place-detail-shell">
        <div class="place-detail-cover">
          ${imageUrl
            ? `<img src="${escapeHtml(imageUrl)}" alt="${escapeHtml(data.title || 'تصویر مکان')}">`
            : '<div class="place-detail-cover-placeholder"><i class="bi bi-image"></i></div>'}
          <span class="place-detail-rating"><i class="bi bi-star-fill"></i>${escapeHtml(ratingLabel(data))}</span>
        </div>

        <section class="place-detail-section">
          <h6><i class="bi bi-info-circle ms-1"></i> درباره این مکان</h6>
          <p class="place-detail-description">${escapeHtml(data.description || 'توضیحی برای این مکان ثبت نشده است.')}</p>
        </section>

        <section class="place-detail-section">
          <h6><i class="bi bi-list-check ms-1"></i> سایر اطلاعات </h6>
          <div class="place-detail-facts">
            <div class="place-detail-fact">
              <span class="place-detail-fact-icon"><i class="bi bi-geo-alt"></i></span>
              <div><small>آدرس</small><strong>${escapeHtml(data.address || 'ثبت نشده')}</strong></div>
            </div>

            <div class="place-detail-fact">
              <span class="place-detail-fact-icon"><i class="bi bi-telephone"></i></span>
              <div><small>تلفن</small><strong>${escapeHtml(data.phone || 'ثبت نشده')}</strong></div>
            </div>

            <div class="place-detail-fact">
              <span class="place-detail-fact-icon"><i class="bi bi-cash-coin"></i></span>
              <div><small>هزینه</small><strong>${escapeHtml(data.priceText || formatPrice(data.price))}</strong></div>
            </div>
          </div>
        </section>

        <section class="place-detail-section">
          <div class="d-flex align-items-center justify-content-between gap-2 mb-2">
            <h6 class="mb-0"><i class="bi bi-chat-square-text ms-1"></i> آخرین نظرات</h6>
          </div>
          <div class="place-detail-comments">${renderComments(data.comments || [])}</div>
        </section>
      </div>

      <div class="place-detail-actions">${actions.join('')}</div>
    `;

    document.getElementById('place-detail-route')?.addEventListener('click', async () => {
      const routeFeature = currentDetailFeature || feature;
      await closePlaceDetail({clearSelection: false});
      startRouteToFeature(routeFeature);
    });
  }

  async function showPlaceDetail(feature) {
    if (!feature?.properties) return;

    currentDetailFeature = feature;
    const requestSerial = ++detailRequestSerial;

    if (isOffcanvasOpen(panelElement)) {
      await waitForOffcanvasHidden(panel, panelElement);
    }

    renderDetailLoading(feature);

    if (!isOffcanvasOpen(placeDetailElement)) {
      placeDetailPanel.show();
    }

    try {
      const fullData = await fetchPlaceExtraData(feature);
      if (requestSerial !== detailRequestSerial) return;
      renderPlaceDetail(fullData, feature);
    } catch (error) {
      if (requestSerial !== detailRequestSerial) return;
      console.error(error);
      placeDetailContent.innerHTML = `<div class="place-detail-error">${escapeHtml(error.message || 'دریافت اطلاعات مکان ناموفق بود.')}</div>`;
    }
  }

  function focusFeature(feature, openDetail = true) {
    if (!feature?.geometry?.coordinates) return;

    const [lng, lat] = feature.geometry.coordinates;
    map.flyTo([lat, lng], 16, {duration: 0.7});

    const marker = findMarkerById(feature.properties.id);
    if (marker) {
      selectMarker(marker);
      if (openDetail) showPlaceDetail(feature);
    }
  }

  function renderResults(features) {
    if (featureCount) {
      featureCount.textContent = `${faNumber.format(features.length)} مکان`;
    }

    if (!resultList) return;

    if (!features.length) {
      resultList.innerHTML = '<div class="empty-state py-4"><span class="empty-state-icon"><i class="bi bi-search"></i></span><h3 class="h5">نتیجه‌ای نیست</h3><p class="text-muted-sp mb-0">فیلتر یا جستجو را تغییر دهید.</p></div>';
      return;
    }

    resultList.innerHTML = features.slice(0, 50).map((feature, index) => {
      const properties = feature.properties;
      const color = categoryColors[properties.category] || categoryColors.OTHER;
      const icon = categoryIcons[properties.category] || categoryIcons.OTHER;

      return `<button class="map-result-item" type="button" data-result-index="${index}">
        <span class="result-marker" style="background:${color}"><i class="bi ${icon}"></i></span>
        <span class="map-result-copy"><strong>${escapeHtml(properties.title)}</strong><small>${escapeHtml(ratingLabel(properties))}</small></span>
        <i class="bi bi-chevron-left"></i>
      </button>`;
    }).join('');

    resultList.querySelectorAll('[data-result-index]').forEach((button) => {
      button.addEventListener('click', () => {
        const feature = features[Number(button.dataset.resultIndex)];
        focusFeature(feature, true);
      });
    });
  }

  function fitPlaces() {
    if (!placeLayer.getLayers().length) return;
    map.fitBounds(placeLayer.getBounds(), {padding: [70, 70], maxZoom: 15});
  }

  async function loadPlaces({fit = true, inspectSingle = false} = {}) {
    await closePlaceDetail({clearSelection: true});
    setLoading(true);

    try {
      const response = await fetch(currentUrl(), {
        headers: {'X-Requested-With': 'XMLHttpRequest'}
      });
      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.error || 'خطا در دریافت مکان‌ها');
      }

      latestFeatures = data.features || [];
      if (data.warning && config.isAdmin) {
        console.warn('Place WFS fallback:', data.warning);
        showRouteStatus(
          `<b>لایه WFS مکان‌ها نیاز به بررسی دارد.</b><span>${escapeHtml(data.warning)}</span>`,
          'error'
        );
      }
      clearSelectedMarker();
      currentDetailFeature = null;
      detailRequestSerial += 1;

      placeLayer.clearLayers();
      placeLayer.addData(data);
      renderResults(latestFeatures);

      if (fit && latestFeatures.length) {
        fitPlaces();
      }

      if ((inspectSingle || selectedPlaceId) && latestFeatures.length === 1) {
        focusFeature(latestFeatures[0], true);
      }

      if (config.routeToId && !routeStarted && latestFeatures.length === 1) {
        routeStarted = true;
        showRouteStatus(
          '<b>مقصد انتخاب شد.</b><span>برای باز کردن مسیر در Google Maps، دکمه مسیریابی را در پنل مکان بزنید.</span>',
          'success'
        );
      }
    } catch (error) {
      console.error(error);
      if (resultList) {
        resultList.innerHTML = `<div class="alert alert-danger border-0 rounded-4">${escapeHtml(error.message || 'دریافت اطلاعات نقشه ناموفق بود.')}</div>`;
      }
    } finally {
      setLoading(false);
    }
  }

  function resetSelectionAndSearch() {
    selectedPlaceId = '';
    searchQuery = '';
    if (searchInput) searchInput.value = '';
    hideSuggestions();
    closePlaceDetail({clearSelection: true});
  }

  document.getElementById('apply-filters')?.addEventListener('click', () => {
    resetSelectionAndSearch();
    loadPlaces({fit: true});
    openMainPanel('results');
  });

  document.getElementById('clear-filters')?.addEventListener('click', () => {
    resetSelectionAndSearch();

    if (categorySelect) categorySelect.value = '';
    if (districtSelect) districtSelect.value = '';
    if (ratingSelect) ratingSelect.value = '';

    document.querySelectorAll('[data-category-chip]').forEach((chip) => {
      chip.classList.remove('is-active');
    });

    loadPlaces({fit: true});
  });

  document.querySelectorAll('[data-category-chip]').forEach((chip) => {
    chip.addEventListener('click', () => {
      const value = chip.dataset.categoryChip || '';

      resetSelectionAndSearch();

      if (categorySelect) {
        categorySelect.value = value;
      }

      document.querySelectorAll('[data-category-chip]').forEach((item) => {
        item.classList.toggle('is-active', item === chip);
      });

      loadPlaces({fit: true});
    });
  });

  document.getElementById('fit-all')?.addEventListener('click', async () => {
    await closePlaceDetail({clearSelection: true});
    fitPlaces();
  });

  const paneTitles = {
    results: ['نتایج', 'مکان‌های قابل مشاهده'],
    filters: ['فیلترها', 'محدود کردن داده‌های نقشه'],
    layers: ['مدیریت لایه‌ها', 'کنترل نمایش داده‌های مکانی'],
    analysis: ['تحلیل دسترسی', 'دسترسی فاصله‌محور به اماکن تفریحی'],
    help: ['راهنمای نقشه', 'کار با ابزارهای سپهران']
  };

  function activatePane(name) {
    document.querySelectorAll('[data-map-pane]').forEach((pane) => {
      pane.classList.toggle('active', pane.dataset.mapPane === name);
    });

    document.querySelectorAll('[data-map-pane-tab]').forEach((tab) => {
      tab.classList.toggle('active', tab.dataset.mapPaneTab === name);
    });

    const [title, subtitle] = paneTitles[name] || paneTitles.results;
    document.getElementById('mapPanelTitle').textContent = title;
    document.getElementById('mapPanelSubtitle').textContent = subtitle;
  }

  document.querySelectorAll('[data-map-panel-target]').forEach((button) => {
    button.addEventListener('click', () => {

      const tooltip = bootstrap.Tooltip.getInstance(button);

      if (tooltip) {
        tooltip.hide();
      }

      button.blur();

      openMainPanel(button.dataset.mapPanelTarget);

    });
  });

  document.querySelectorAll('[data-map-pane-tab]').forEach((button) => {
    button.addEventListener('click', () => activatePane(button.dataset.mapPaneTab));
  });

  let autocompleteTimer = null;
  let activeSuggestion = -1;

  function hideSuggestions() {
    if (!suggestionsBox) return;
    suggestionsBox.hidden = true;
    suggestionsBox.innerHTML = '';
    activeSuggestion = -1;
  }

  function renderSuggestions(results) {
    if (!suggestionsBox) return;

    activeSuggestion = -1;

    if (!results.length) {
      suggestionsBox.innerHTML = '<div class="suggestion-empty"><i class="bi bi-search"></i> نتیجه‌ای پیدا نشد.</div>';
      suggestionsBox.hidden = false;
      return;
    }

    suggestionsBox.innerHTML = results.map((item) => `
      <button class="map-suggestion" type="button" data-id="${escapeHtml(item.id)}" data-title="${escapeHtml(item.title)}">
        <span class="map-suggestion-icon"><i class="bi bi-geo-alt-fill"></i></span>
        <span class="map-suggestion-copy">
          <strong>${escapeHtml(item.title)}</strong>
          <small>${escapeHtml(item.category)}${item.address ? ` · ${escapeHtml(item.address)}` : ''}</small>
        </span>
        <i class="bi bi-arrow-left map-suggestion-arrow"></i>
      </button>
    `).join('');

    suggestionsBox.hidden = false;

    suggestionsBox.querySelectorAll('.map-suggestion').forEach((button) => {
      button.addEventListener('click', () => chooseSuggestion(button));
    });
  }

  function chooseSuggestion(button) {
    selectedPlaceId = button.dataset.id;
    searchQuery = '';
    searchInput.value = button.dataset.title;
    hideSuggestions();
    loadPlaces({fit: true, inspectSingle: true});
  }

  async function fetchSuggestions(query) {
    try {
      const response = await fetch(`${config.searchUrl}?q=${encodeURIComponent(query)}`, {
        headers: {'X-Requested-With': 'XMLHttpRequest'}
      });
      const data = await response.json();
      renderSuggestions(data.results || []);
    } catch (_) {
      hideSuggestions();
    }
  }

  searchInput?.addEventListener('input', () => {
    selectedPlaceId = '';
    const query = searchInput.value.trim();
    window.clearTimeout(autocompleteTimer);

    if (query.length < 2) {
      hideSuggestions();
      return;
    }

    autocompleteTimer = window.setTimeout(() => fetchSuggestions(query), 220);
  });

  searchInput?.addEventListener('keydown', (event) => {
    const buttons = suggestionsBox ? [...suggestionsBox.querySelectorAll('.map-suggestion')] : [];

    if (!suggestionsBox?.hidden && buttons.length && ['ArrowDown', 'ArrowUp'].includes(event.key)) {
      event.preventDefault();
      activeSuggestion = event.key === 'ArrowDown'
        ? (activeSuggestion + 1) % buttons.length
        : (activeSuggestion - 1 + buttons.length) % buttons.length;

      buttons.forEach((button, index) => {
        button.classList.toggle('is-active', index === activeSuggestion);
      });

      buttons[activeSuggestion].scrollIntoView({block: 'nearest'});
      return;
    }

    if (event.key === 'Enter') {
      event.preventDefault();

      if (activeSuggestion >= 0 && buttons[activeSuggestion]) {
        chooseSuggestion(buttons[activeSuggestion]);
        return;
      }

      selectedPlaceId = '';
      searchQuery = searchInput.value.trim();
      hideSuggestions();
      closePlaceDetail({clearSelection: true});
      loadPlaces({fit: true});
      openMainPanel('results');
    }

    if (event.key === 'Escape') {
      hideSuggestions();
    }
  });

  document.getElementById('map-search-clear')?.addEventListener('click', () => {
    resetSelectionAndSearch();
    loadPlaces({fit: true});
  });

  document.addEventListener('click', (event) => {
    const overlay = document.getElementById('map-search-overlay');
    if (overlay && !overlay.contains(event.target)) hideSuggestions();
  });

  document.getElementById('places-layer-toggle')?.addEventListener('change', (event) => {
    if (event.target.checked) {
      placeLayer.addTo(map);
    } else if (map.hasLayer(placeLayer)) {
      map.removeLayer(placeLayer);
    }
  });

  const geoserverPlaceToggle = document.getElementById('geoserver-place-toggle');
  if (geoserverPlaceToggle && optionalPlaceWms) {
    geoserverPlaceToggle.addEventListener('change', () => {
      if (geoserverPlaceToggle.checked) {
        optionalPlaceWms.addTo(map);
      } else if (map.hasLayer(optionalPlaceWms)) {
        map.removeLayer(optionalPlaceWms);
      }
    });
  }

  const districtBoundaryToggle = document.getElementById(
    'district-boundary-toggle'
  );

  function districtBoundaryStyle(selected = false) {
    return {
      color: selected ? '#d4574f' : '#0047AB',
      weight: selected ? 4 : 2.4,
      opacity: 0.95,
      lineCap: 'round',
      lineJoin: 'round',
      fillColor: selected ? '#f3a39d' : '#ffffff',
      fillOpacity: selected ? 0.28 : 0.10
    };
  }

  function districtNameFromProperties(properties = {}) {
    return properties.name || properties.title || properties.district_name || (
      properties.number || properties.district_no
        ? `منطقه ${properties.number || properties.district_no}`
        : 'منطقه تهران'
    );
  }

  function districtLookupKeys(properties = {}) {
    const keys = [];
    const number = properties.number ?? properties.district_no ?? properties.region_no ?? properties.zone;
    const name = properties.name ?? properties.title ?? properties.district_name;
    if (number !== undefined && number !== null && String(number).trim()) {
      keys.push(`number:${String(number).trim()}`);
    }
    if (name) keys.push(`name:${String(name).trim().toLowerCase()}`);
    return keys;
  }

  async function loadDistrictStatistics() {
    if (districtStatsPromise) return districtStatsPromise;

    const url = String(config.districtStatsUrl || '').trim();
    if (!url) throw new Error('آدرس گزارش آماری مناطق تعریف نشده است.');

    districtStatsPromise = fetch(url, {
      credentials: 'same-origin',
      cache: 'no-store',
      headers: {
        'X-Requested-With': 'XMLHttpRequest',
        'Accept': 'application/json'
      }
    }).then(async (response) => {
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || 'دریافت آمار مناطق ناموفق بود.');
      if (data.type !== 'FeatureCollection' || !Array.isArray(data.features)) {
        throw new Error('ساختار گزارش آماری مناطق معتبر نیست.');
      }

      districtStatsIndex = new Map();
      data.features.forEach((feature) => {
        const properties = feature.properties || {};
        districtLookupKeys(properties).forEach((key) => districtStatsIndex.set(key, properties));
      });
      return data;
    }).catch((error) => {
      districtStatsPromise = null;
      throw error;
    });

    return districtStatsPromise;
  }

  function findDistrictStatistics(boundaryProperties = {}) {
    for (const key of districtLookupKeys(boundaryProperties)) {
      if (districtStatsIndex.has(key)) return districtStatsIndex.get(key);
    }
    return null;
  }

  function districtStatValue(properties, field) {
    const value = Number(properties?.[field] ?? 0);
    return faNumber.format(Number.isFinite(value) ? value : 0);
  }

  function districtPopupHtml(properties) {
    const title = escapeHtml(districtNameFromProperties(properties));
    return `
      <div class="district-popup">
        <h4><i class="bi bi-bar-chart-fill"></i> ${title}</h4>
        <div class="district-popup-grid">
          <span>کل اماکن<strong>${districtStatValue(properties, 'place_count')}</strong></span>
          <span>پارک‌ها<strong>${districtStatValue(properties, 'parks')}</strong></span>
          <span>شهربازی‌ها<strong>${districtStatValue(properties, 'amusements')}</strong></span>
          <span>مجموعه تفریحی<strong>${districtStatValue(properties, 'recreational')}</strong></span>
          <span>بوستان جنگلی<strong>${districtStatValue(properties, 'forests')}</strong></span>
          <span>سایر<strong>${districtStatValue(properties, 'others')}</strong></span>
        </div>
      </div>`;
  }

  function renderDistrictReport(properties) {
    const help = document.getElementById('district-report-help');
    const content = document.getElementById('district-report-content');
    if (!content) return;

    if (help) help.textContent = `${districtNameFromProperties(properties)} انتخاب شده است.`;
    content.className = 'district-report-grid';
    content.innerHTML = `
      <div class="district-report-item total"><span>کل اماکن منطقه</span><strong>${districtStatValue(properties, 'place_count')}</strong></div>
      <div class="district-report-item"><span>پارک</span><strong>${districtStatValue(properties, 'parks')}</strong></div>
      <div class="district-report-item"><span>شهربازی</span><strong>${districtStatValue(properties, 'amusements')}</strong></div>
      <div class="district-report-item"><span>مجموعه تفریحی</span><strong>${districtStatValue(properties, 'recreational')}</strong></div>
      <div class="district-report-item"><span>بوستان جنگلی</span><strong>${districtStatValue(properties, 'forests')}</strong></div>
      <div class="district-report-item"><span>سایر</span><strong>${districtStatValue(properties, 'others')}</strong></div>`;
  }

  async function showDistrictStatistics(boundaryFeature, layer) {
    try {
      await loadDistrictStatistics();
      const boundaryProperties = boundaryFeature.properties || {};
      const statistics = findDistrictStatistics(boundaryProperties);
      if (!statistics) throw new Error('برای این منطقه رکورد آماری متناظر پیدا نشد.');

      if (selectedDistrictLayer && selectedDistrictLayer !== layer) {
        selectedDistrictLayer.setStyle(districtBoundaryStyle(false));
      }
      selectedDistrictLayer = layer;
      layer.setStyle(districtBoundaryStyle(true));
      layer.bringToFront();
      layer.bindPopup(districtPopupHtml(statistics), {maxWidth: 320}).openPopup();
      renderDistrictReport(statistics);
    } catch (error) {
      console.error('District statistics failed:', error);
      showRouteStatus(escapeHtml(error.message || 'دریافت گزارش منطقه ناموفق بود.'), 'error');
    }
  }

  async function ensureDistrictBoundaryLayer() {
    if (districtBoundaryLoaded && districtBoundaryLayer) {
      return districtBoundaryLayer;
    }

    const boundaryUrl = String(config.districtBoundaryUrl || '').trim();

    if (!boundaryUrl) {
      throw new Error('آدرس API مرز مناطق در تنظیمات نقشه تعریف نشده است.');
    }

    const response = await fetch(boundaryUrl, {
      method: 'GET',
      credentials: 'same-origin',
      cache: 'no-store',
      headers: {
        'X-Requested-With': 'XMLHttpRequest',
        'Accept': 'application/json'
      }
    });

    const contentType = response.headers.get('content-type') || '';

    if (!contentType.includes('application/json')) {
      const rawResponse = await response.text();
      console.error('District boundary API returned non-JSON:', rawResponse.slice(0, 500));
      throw new Error('پاسخ API مرز مناطق از نوع JSON نیست.');
    }

    const data = await response.json();

    if (!response.ok) {
      throw new Error(data.error || `دریافت مرز مناطق ناموفق بود (${response.status}).`);
    }

    if (data.type !== 'FeatureCollection' || !Array.isArray(data.features)) {
      throw new Error('ساختار GeoJSON مناطق معتبر نیست.');
    }

    if (!data.features.length) {
      throw new Error('هیچ عارضه‌ای برای مرز مناطق دریافت نشد.');
    }

    districtBoundaryLayer = L.geoJSON(data, {
      pane: 'districtBoundaryPane',

      style: () => districtBoundaryStyle(false),

      onEachFeature: (feature, layer) => {
        const properties = feature.properties || {};

        const districtName = districtNameFromProperties(properties);

        layer.bindTooltip(escapeHtml(districtName), {
          sticky: true,
          direction: 'top'
        });

        layer.on('click', () => {
          showDistrictStatistics(feature, layer);
        });
      }
    });

    const bounds = districtBoundaryLayer.getBounds();

    if (!bounds.isValid()) {
      districtBoundaryLayer = null;
      throw new Error('محدوده هندسی لایه مناطق معتبر نیست.');
    }

    districtBoundaryLoaded = true;

    console.info('District boundary layer prepared', {
      url: boundaryUrl,
      featureCount: data.features.length,
      bounds: bounds.toBBoxString()
    });

    return districtBoundaryLayer;
  }

  districtBoundaryToggle?.addEventListener('change', async () => {
    try {
      setLoading(true);

      if (districtBoundaryToggle.checked) {
        const layer = await ensureDistrictBoundaryLayer();

        if (!map.hasLayer(layer)) {
          layer.addTo(map);
        }

        // Move the map to the districts only when they are outside the current view.
        const layerBounds = layer.getBounds();
        if (layerBounds.isValid() && !map.getBounds().intersects(layerBounds)) {
          map.fitBounds(layerBounds, {
            padding: [30, 30],
            maxZoom: 12
          });
        }

        console.info('District boundary layer added to map', {
          featureCount: layer.getLayers().length,
          bounds: layerBounds.toBBoxString()
        });
      } else if (
        districtBoundaryLayer &&
        map.hasLayer(districtBoundaryLayer)
      ) {
        map.removeLayer(districtBoundaryLayer);
        console.info('District boundary layer removed from map');
      }
    } catch (error) {
      console.error('District WFS layer error:', error);

      districtBoundaryToggle.checked = false;

      showRouteStatus(
        escapeHtml(error.message || 'دریافت لایه مناطق ناموفق بود.'),
        'error'
      );
    } finally {
      setLoading(false);
    }
  });


  const accessDecimal = new Intl.NumberFormat('fa-IR', {
    maximumFractionDigits: 2
  });

  function accessibilityColor(score) {
    if (score >= 3) return '#084081';
    if (score >= 1.5) return '#0868ac';
    if (score >= 0.75) return '#43a2ca';
    if (score > 0) return '#a8ddb5';
    return '#f7fcf0';
  }

  function accessibilityLabel(score) {
    if (score >= 3) return 'دسترسی بسیار خوب';
    if (score >= 1.5) return 'دسترسی خوب';
    if (score >= 0.75) return 'دسترسی متوسط';
    if (score > 0) return 'دسترسی ضعیف';
    return 'فاقد دسترسی در شعاع تحلیل';
  }

  async function fetchFeatureCollection(url, label) {
    const cleanUrl = String(url || '').trim();

    if (!cleanUrl) {
      throw new Error(`آدرس ${label} در تنظیمات نقشه تعریف نشده است.`);
    }

    const response = await fetch(cleanUrl, {
      method: 'GET',
      credentials: 'same-origin',
      cache: 'no-store',
      headers: {
        'X-Requested-With': 'XMLHttpRequest',
        'Accept': 'application/json'
      }
    });

    const contentType = response.headers.get('content-type') || '';

    if (!contentType.includes('application/json')) {
      const rawResponse = await response.text();
      console.error(`${label} API returned non-JSON:`, rawResponse.slice(0, 500));
      throw new Error(`پاسخ ${label} از نوع GeoJSON نیست.`);
    }

    const data = await response.json();

    if (!response.ok) {
      throw new Error(data.error || `دریافت ${label} ناموفق بود (${response.status}).`);
    }

    if (data.type !== 'FeatureCollection' || !Array.isArray(data.features)) {
      throw new Error(`ساختار GeoJSON ${label} معتبر نیست.`);
    }

    return data;
  }

  function createAccessibilityMask(boundaries) {
    const polygonCoordinates = [];

    for (const feature of boundaries.features || []) {
      const geometry = feature?.geometry;

      if (geometry?.type === 'Polygon') {
        polygonCoordinates.push(geometry.coordinates);
      } else if (geometry?.type === 'MultiPolygon') {
        polygonCoordinates.push(...geometry.coordinates);
      }
    }

    if (!polygonCoordinates.length) {
      throw new Error('هندسه پلیگونی معتبری برای محدوده تهران وجود ندارد.');
    }

    return turf.multiPolygon(polygonCoordinates, {
      name: 'Tehran accessibility mask'
    });
  }

  const nextAnimationFrame = () => new Promise((resolve) => {
    window.requestAnimationFrame(() => resolve());
  });

  function haversineDistanceKm(coordA, coordB) {
    const [lon1, lat1] = coordA;
    const [lon2, lat2] = coordB;
    const toRadians = Math.PI / 180;

    const phi1 = lat1 * toRadians;
    const phi2 = lat2 * toRadians;
    const deltaPhi = (lat2 - lat1) * toRadians;
    const deltaLambda = (lon2 - lon1) * toRadians;

    const sinPhi = Math.sin(deltaPhi / 2);
    const sinLambda = Math.sin(deltaLambda / 2);

    const a = (
      (sinPhi * sinPhi) +
      Math.cos(phi1) * Math.cos(phi2) * (sinLambda * sinLambda)
    );

    return 6371.0088 * 2 * Math.atan2(
      Math.sqrt(a),
      Math.sqrt(1 - a)
    );
  }

  async function buildAccessibilityGrid(places, boundaries) {
    const activePoints = (places.features || [])
      .filter((feature) => (
        feature?.geometry?.type === 'Point' &&
        Array.isArray(feature.geometry.coordinates) &&
        feature.geometry.coordinates.length >= 2 &&
        feature.properties?.is_enabled !== false
      ))
      .map((feature) => feature.geometry.coordinates);

    if (!activePoints.length) {
      throw new Error('هیچ مکان فعال دارای مختصات برای تحلیل دسترسی وجود ندارد.');
    }

    const cityMask = createAccessibilityMask(boundaries);
    const cityBbox = turf.bbox(cityMask);

    // Do not pass the complex 22-district MultiPolygon as hexGrid's mask.
    // Intersecting every small hexagon with that mask is one of the slowest steps.
    const rawGrid = turf.hexGrid(
      cityBbox,
      ACCESS_CELL_DIAMETER_KM,
      {units: 'kilometers'}
    );

    const acceptedCells = [];

    for (let index = 0; index < rawGrid.features.length; index += 1) {
      const cell = rawGrid.features[index];
      const center = turf.centroid(cell);

      if (!turf.booleanPointInPolygon(center, cityMask, {
        ignoreBoundary: false
      })) {
        continue;
      }

      const centerCoordinates = center.geometry.coordinates;
      let accessScore = 0;
      let nearbyCount = 0;
      let nearestDistanceKm = Infinity;

      for (const pointCoordinates of activePoints) {
        const distanceKm = haversineDistanceKm(
          centerCoordinates,
          pointCoordinates
        );

        if (distanceKm < nearestDistanceKm) {
          nearestDistanceKm = distanceKm;
        }

        if (distanceKm <= ACCESS_RADIUS_KM) {
          nearbyCount += 1;
          accessScore += Math.max(
            0,
            1 - (distanceKm / ACCESS_RADIUS_KM)
          );
        }
      }

      cell.properties = {
        ...(cell.properties || {}),
        access_score: Number(accessScore.toFixed(2)),
        nearby_count: nearbyCount,
        nearest_km: Number.isFinite(nearestDistanceKm)
          ? Number(nearestDistanceKm.toFixed(2))
          : null
      };

      acceptedCells.push(cell);

      // Yield to the browser periodically so the UI and spinner stay responsive.
      if (acceptedCells.length % ACCESS_BATCH_SIZE === 0) {
        await nextAnimationFrame();
      }
    }

    return {
      grid: turf.featureCollection(acceptedCells),
      activePointCount: activePoints.length,
      rawCellCount: rawGrid.features.length
    };
  }

  function createAccessibilityLeafletLayer(grid) {
    return L.geoJSON(grid, {
      pane: 'accessibilityPane',
      renderer: accessibilityRenderer,
      smoothFactor: 1.2,
      style: (feature) => {
        const score = Number(feature.properties?.access_score || 0);

        return {
          color: '#ffffff',
          weight: 0.55,
          opacity: 0.7,
          fillColor: accessibilityColor(score),
          fillOpacity: 0.72
        };
      },
      onEachFeature: (feature, layer) => {
        const properties = feature.properties || {};
        const score = Number(properties.access_score || 0);
        const nearestText = properties.nearest_km == null
          ? 'نامشخص'
          : `${accessDecimal.format(properties.nearest_km)} کیلومتر`;

        layer.bindTooltip(`
          <strong>${escapeHtml(accessibilityLabel(score))}</strong><br>
          امتیاز دسترسی: ${accessDecimal.format(score)}<br>
          مکان در شعاع ${accessDecimal.format(ACCESS_RADIUS_KM)} کیلومتر:
          ${faNumber.format(properties.nearby_count || 0)}<br>
          نزدیک‌ترین مکان: ${escapeHtml(nearestText)}
        `, {
          sticky: true,
          direction: 'top'
        });
      }
    });
  }

  function updateAccessibilitySummary(cellCount, placeCount) {
    const cellCountElement = document.getElementById('accessibility-cell-count');
    const placeCountElement = document.getElementById('accessibility-place-count');
    const updateElement = document.getElementById('accessibility-updated-at');

    if (cellCountElement) {
      cellCountElement.textContent = faNumber.format(cellCount);
    }

    if (placeCountElement) {
      placeCountElement.textContent = faNumber.format(placeCount);
    }

    if (updateElement) {
      updateElement.textContent = new Intl.DateTimeFormat('fa-IR', {
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit'
      }).format(new Date());
    }
  }

  async function refreshAccessibilityLayer({showLoading = true} = {}) {
    if (accessibilityRefreshPromise) {
      return accessibilityRefreshPromise;
    }

    accessibilityRefreshPromise = (async () => {
      if (typeof turf === 'undefined') {
        throw new Error('کتابخانه Turf.js بارگذاری نشده است.');
      }

      if (showLoading) setLoading(true);

      try {
        const [places, boundaries] = await Promise.all([
          fetchFeatureCollection(config.placesUrl, 'مکان‌ها'),
          accessibilityBoundaryData
            ? Promise.resolve(accessibilityBoundaryData)
            : fetchFeatureCollection(config.districtBoundaryUrl, 'مرز تهران')
        ]);

        accessibilityBoundaryData = boundaries;

        const result = await buildAccessibilityGrid(places, boundaries);
        const newLayer = createAccessibilityLeafletLayer(result.grid);
        const accessibilityToggle = document.getElementById('accessibility-toggle');
        const shouldBeVisible = Boolean(accessibilityToggle?.checked);

        if (accessibilityLayer && map.hasLayer(accessibilityLayer)) {
          map.removeLayer(accessibilityLayer);
        }

        accessibilityLayer = newLayer;

        if (shouldBeVisible) {
          accessibilityLayer.addTo(map);
        }

        updateAccessibilitySummary(
          result.grid.features.length,
          result.activePointCount
        );

        console.info('Accessibility layer rebuilt', {
          cells: result.grid.features.length,
          places: result.activePointCount,
          displayedCells: result.grid.features.length,
          generatedCells: result.rawCellCount,
          cellDiameterKm: ACCESS_CELL_DIAMETER_KM,
          radiusKm: ACCESS_RADIUS_KM
        });

        return accessibilityLayer;
      } finally {
        if (showLoading) setLoading(false);
      }
    })();

    try {
      return await accessibilityRefreshPromise;
    } finally {
      accessibilityRefreshPromise = null;
    }
  }

  function stopAccessibilityAutoRefresh() {
    if (accessibilityRefreshTimer) {
      window.clearInterval(accessibilityRefreshTimer);
      accessibilityRefreshTimer = null;
    }
  }

  function startAccessibilityAutoRefresh() {
    stopAccessibilityAutoRefresh();

    accessibilityRefreshTimer = window.setInterval(() => {
      const toggle = document.getElementById('accessibility-toggle');

      if (toggle?.checked && document.visibilityState === 'visible') {
        refreshAccessibilityLayer({showLoading: false}).catch((error) => {
          console.error('Automatic accessibility refresh failed:', error);
        });
      }
    }, ACCESS_REFRESH_MS);
  }

  if (config.isAdmin) {
    const densityToggle = document.getElementById('district-density-toggle');

    const districtWmsUrl = String(config.districtWmsUrl || '').trim();
    const districtWmsLayerName = String(config.districtWmsLayer || '').trim();

    if (districtWmsUrl && districtWmsLayerName) {
      districtWmsLayer = L.tileLayer.wms(districtWmsUrl, {
        layers: districtWmsLayerName,
        styles: '',
        format: 'image/png',
        transparent: true,
        tiled: true,
        version: '1.1.1',
        pane: 'districtPane',
        opacity: 0.78,
        crossOrigin: true
      });

      let wmsErrorShown = false;

      districtWmsLayer.on('loading', () => {
        wmsErrorShown = false;
      });

      districtWmsLayer.on('tileerror', (event) => {
        console.error('District WMS tile error:', event);

        if (!wmsErrorShown) {
          wmsErrorShown = true;

          showRouteStatus(
            'دریافت هیت‌مپ WMS از GeoServer ناموفق بود. آدرس WMS، نام لایه، دسترسی و CORS را بررسی کنید.',
            'error'
          );
        }
      });
    }

    densityToggle?.addEventListener('change', () => {
      if (!districtWmsLayer) {
        densityToggle.checked = false;

        showRouteStatus(
          'تنظیمات WMS هیت‌مپ کامل نیست. GEOSERVER_DISTRICT_WMS_URL و GEOSERVER_DISTRICT_LAYER را تنظیم کنید.',
          'error'
        );

        return;
      }

      if (densityToggle.checked) {
        if (!map.hasLayer(districtWmsLayer)) {
          districtWmsLayer.addTo(map);
        }
      } else if (map.hasLayer(districtWmsLayer)) {
        map.removeLayer(districtWmsLayer);
      }
    });


    const accessibilityToggle = document.getElementById('accessibility-toggle');

    accessibilityToggle?.addEventListener('change', async () => {
      try {
        if (accessibilityToggle.checked) {
          await refreshAccessibilityLayer({showLoading: true});
          startAccessibilityAutoRefresh();

          showRouteStatus(
            '<b>تحلیل دسترسی فعال شد.</b><span>هر مکان تا شعاع ۱٫۵ کیلومتر و متناسب با فاصله اثر می‌گذارد.</span>',
            'success'
          );
        } else {
          stopAccessibilityAutoRefresh();

          if (accessibilityLayer && map.hasLayer(accessibilityLayer)) {
            map.removeLayer(accessibilityLayer);
          }
        }
      } catch (error) {
        console.error('Accessibility analysis error:', error);
        accessibilityToggle.checked = false;
        stopAccessibilityAutoRefresh();

        showRouteStatus(
          escapeHtml(error.message || 'ساخت لایه دسترسی ناموفق بود.'),
          'error'
        );
      }
    });

    document.addEventListener('visibilitychange', () => {
      if (
        document.visibilityState === 'visible' &&
        accessibilityToggle?.checked
      ) {
        refreshAccessibilityLayer({showLoading: false}).catch((error) => {
          console.error('Accessibility refresh after visibility change failed:', error);
        });
      }
    });

    window.addEventListener('pageshow', (event) => {
      if (event.persisted && accessibilityToggle?.checked) {
        refreshAccessibilityLayer({showLoading: false}).catch((error) => {
          console.error('Accessibility refresh after pageshow failed:', error);
        });
      }
    });

    const addButton = document.getElementById('toggle-add-mode');
    addButton?.addEventListener('click', async () => {
      await closePlaceDetail({clearSelection: true});
      addMode = !addMode;
      addButton.classList.toggle('active', addMode);
      workspace.classList.toggle('add-mode', addMode);
      showRouteStatus(
        addMode
          ? '<b>حالت ثبت مکان فعال شد.</b><span>روی نقطه موردنظر نقشه کلیک کنید.</span>'
          : '<span>حالت ثبت مکان غیرفعال شد.</span>',
        'success'
      );
    });

    map.on('click', (event) => {
      if (!addMode) return;

      const url = `${config.createUrl}?lat=${event.latlng.lat.toFixed(6)}&lng=${event.latlng.lng.toFixed(6)}`;
      showRouteStatus(
        `<b>مختصات انتخاب شد.</b><span>${event.latlng.lat.toFixed(5)}, ${event.latlng.lng.toFixed(5)}</span><a class="btn btn-primary btn-sm" href="${escapeHtml(url)}"><i class="bi bi-plus-lg"></i> باز کردن فرم ثبت</a>`,
        'success'
      );
    });

    document.getElementById('export-map-image')?.addEventListener('click', async (event) => {
      const button = event.currentTarget;
      const original = button.innerHTML;
      button.disabled = true;
      button.innerHTML = '<span class="spinner-border spinner-border-sm"></span>';

      try {
        await closeAllPanels({clearSelection: true});
        map.invalidateSize();
        await new Promise((resolve) => window.setTimeout(resolve, 250));

        if (typeof html2canvas === 'undefined') {
          throw new Error('کتابخانه خروجی تصویر بارگذاری نشده است.');
        }

        const canvas = await html2canvas(document.getElementById('map-export-area'), {
          useCORS: true,
          allowTaint: false,
          backgroundColor: '#ffffff',
          scale: Math.min(window.devicePixelRatio || 1, 2),
          logging: false
        });

        const link = document.createElement('a');
        const stamp = new Date().toISOString().replaceAll(':', '-').slice(0, 19);
        link.download = `sepehran-map-${stamp}.png`;
        link.href = canvas.toDataURL('image/png');
        link.click();
      } catch (error) {
        console.error(error);
        showRouteStatus(error.message || 'خروجی تصویر ناموفق بود. CORS لایه‌های خارجی و GeoServer را بررسی کنید.', 'error');
      } finally {
        button.disabled = false;
        button.innerHTML = original;
      }
    });
  }

  document.getElementById('locate-user')?.addEventListener('click', async () => {
    await closePlaceDetail({clearSelection: true});

    if (!navigator.geolocation) {
      showRouteStatus('مرورگر شما دریافت موقعیت را پشتیبانی نمی‌کند.', 'error');
      return;
    }

    showRouteStatus('<b>در حال دریافت موقعیت...</b><span>لطفاً اجازه Location را تأیید کنید.</span>');

    navigator.geolocation.getCurrentPosition((position) => {
      const latlng = [position.coords.latitude, position.coords.longitude];

      if (userLocationLayer) map.removeLayer(userLocationLayer);
      if (userAccuracyLayer) map.removeLayer(userAccuracyLayer);

      userAccuracyLayer = L.circle(latlng, {
        radius: Math.min(position.coords.accuracy || 0, 1000),
        color: '#3980d7',
        weight: 1,
        fillColor: '#3980d7',
        fillOpacity: .08
      }).addTo(map);

      userLocationLayer = L.circleMarker(latlng, {
        radius: 8,
        color: '#fff',
        weight: 3,
        fillColor: '#3980d7',
        fillOpacity: 1
      }).bindTooltip('موقعیت فعلی شما').addTo(map);

      map.flyTo(latlng, 15, {duration: .7});
      showRouteStatus('<b>موقعیت شما پیدا شد.</b><span>نقطه آبی روی نقشه نمایش داده شده است.</span>', 'success');
    }, () => {
      showRouteStatus('دسترسی به موقعیت ممکن نشد. تنظیمات Location مرورگر را بررسی کنید.', 'error');
    }, {
      enableHighAccuracy: true,
      timeout: 15000,
      maximumAge: 60000
    });
  });

  function showRouteStatus(message, kind = '') {
    if (!routeStatus) return;
    routeStatus.hidden = false;
    routeStatus.className = `route-status ${kind}`.trim();
    if (routeStatusContent) {
      routeStatusContent.innerHTML = message;
    } else {
      routeStatus.innerHTML = message;
    }
  }

  function clearRoute() {
    if (routeStatus) {
      routeStatus.hidden = true;
      if (routeStatusContent) routeStatusContent.innerHTML = '';
    }
  }

  routeClearBtn?.addEventListener('click', clearRoute);

  function startRouteToFeature(feature) {
    if (!feature?.geometry?.coordinates) {
      showRouteStatus('مختصات مقصد در دسترس نیست.', 'error');
      return;
    }

    const [endLng, endLat] = feature.geometry.coordinates;
    if (!Number.isFinite(Number(endLat)) || !Number.isFinite(Number(endLng))) {
      showRouteStatus('مختصات مقصد معتبر نیست.', 'error');
      return;
    }

    if (!window.SepehranRoutes?.openGoogleRoute) {
      showRouteStatus('ماژول مسیریابی Google Maps بارگذاری نشده است.', 'error');
      return;
    }

    window.SepehranRoutes.openGoogleRoute(endLat, endLng);
  }

  panelElement.addEventListener('show.bs.offcanvas', () => {
    setPanelLayout('main');
  });

  panelElement.addEventListener('hidden.bs.offcanvas', () => {
    if (!isOffcanvasOpen(placeDetailElement)) {
      setPanelLayout('');
    }
  });

  placeDetailElement.addEventListener('show.bs.offcanvas', () => {
    setPanelLayout('detail');
  });

  placeDetailElement.addEventListener('hidden.bs.offcanvas', () => {
    detailRequestSerial += 1;
    currentDetailFeature = null;
    clearSelectedMarker();

    if (!isOffcanvasOpen(panelElement)) {
      setPanelLayout('');
    }
  });

  window.addEventListener('resize', () => map.invalidateSize(), {passive: true});

  loadPlaces({
    fit: true,
    inspectSingle: Boolean(config.initialPlaceId)
  });
})();
