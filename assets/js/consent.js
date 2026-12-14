/*
 * Consent and advertising setup. Must load before CookieYes, gtag and adsbygoogle.js.
 *
 * 1. Google Consent Mode v2: everything denied until the visitor chooses.
 * 2. AdSense: non-personalised ads only, and no ad requests until the
 *    visitor accepts "Advertisement" cookies in the CookieYes banner.
 * 3. Listens for CookieYes consent events and updates both.
 */
(function () {
  window.dataLayer = window.dataLayer || [];
  window.gtag = window.gtag || function () { window.dataLayer.push(arguments); };

  gtag('consent', 'default', {
    ad_storage: 'denied',
    ad_user_data: 'denied',
    ad_personalization: 'denied',
    analytics_storage: 'denied',
    functionality_storage: 'granted',
    security_storage: 'granted',
    wait_for_update: 500
  });

  var ads = (window.adsbygoogle = window.adsbygoogle || []);
  ads.requestNonPersonalizedAds = 1;
  ads.pauseAdRequests = 1;

  function apply(categories) {
    if (!categories) return;
    var adsOk = !!categories.advertisement;
    var analyticsOk = !!categories.analytics;

    gtag('consent', 'update', {
      ad_storage: adsOk ? 'granted' : 'denied',
      ad_user_data: adsOk ? 'granted' : 'denied',
      ad_personalization: 'denied', // never personalised: the site is used by children
      analytics_storage: analyticsOk ? 'granted' : 'denied'
    });

    var a = (window.adsbygoogle = window.adsbygoogle || []);
    a.requestNonPersonalizedAds = 1;
    a.pauseAdRequests = adsOk ? 0 : 1;
  }

  function fromCookieYes() {
    if (typeof window.getCkyConsent !== 'function') return;
    var consent = window.getCkyConsent();
    if (consent && consent.categories) apply(consent.categories);
  }

  // Fires when the banner loads (covers returning visitors who already chose).
  document.addEventListener('cookieyes_banner_load', fromCookieYes);
  // Fires when the visitor accepts, rejects or changes their choices.
  document.addEventListener('cookieyes_consent_update', fromCookieYes);
})();
