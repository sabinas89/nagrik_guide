// Settings for the site
const CONFIG = {
  // Link to your report form. %ID% is replaced by the entry's id. Leave '' to hide the link.
  REPORT_URL: '',
  // Show a "may be out of date" note when an entry has not been checked for this many days
  STALE_DAYS: 90,
  // The state and city this site shows. Codes come from data/locations.json.
  // Schemes marked "ALL" or this state are shown, and problems and places for this city.
  LOCATION: { state: 'MH', city: 'nagpur' },
  // The site's public address, used by tools/build.py for search engines (sitemap, page links).
  // Change it to 'https://nagrikguide.in/' once the domain works.
  SITE_URL: 'https://sabinas89.github.io/nagrik_guide/'
};
