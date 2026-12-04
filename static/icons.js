/* Allo SVG icon set — 24x24 stroke icons, currentColor, no build step.
   Usage: alloIcon('name') returns <svg> markup; window.AlloIcons has raw paths. */
(function () {
  'use strict';

  var P = {
    path: '<path d="M5 20V9a7 7 0 0 1 14 0v11"/><path d="M9 20v-9a3 3 0 0 1 6 0v9"/>',
    practice: '<path d="M6.5 6.5v11M17.5 6.5v11M3.5 9.5v5M20.5 9.5v5M6.5 12h11"/>',
    mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3M9 21h6"/>',
    chat: '<path d="M21 12a8 8 0 0 1-8 8H4l2.2-3A8 8 0 1 1 21 12z"/>',
    medal: '<circle cx="12" cy="14.5" r="5.5"/><path d="M8.5 9.5 6 3h5l1 3.5L13 3h5l-2.5 6.5"/><path d="m12 12 .8 1.7 1.7.2-1.3 1.2.4 1.8-1.6-.9-1.6.9.4-1.8-1.3-1.2 1.7-.2z"/>',
    chart: '<path d="M4 4v16h16"/><path d="m7.5 14.5 3.5-4 3 2.5 4.5-6"/>',
    search: '<circle cx="10.5" cy="10.5" r="6.5"/><path d="m15.5 15.5 4.5 4.5"/>',
    doc: '<path d="M14 3H7a1.5 1.5 0 0 0-1.5 1.5v15A1.5 1.5 0 0 0 7 21h10a1.5 1.5 0 0 0 1.5-1.5V7.5z"/><path d="M14 3v4.5h4.5M8.5 12h7M8.5 16h7M8.5 8h2"/>',
    book: '<path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H19v14H6.5A2.5 2.5 0 0 0 4 19.5z"/><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H19v4H6.5A2.5 2.5 0 0 1 4 19.5z"/>',
    flame: '<path d="M12 21c3.9 0 6.5-2.4 6.5-6 0-4.5-4-6.5-5-10.5-1.5 2-2 3.5-2 5 0 1.5-1 2-2 1 0 2-1.5 3-1.5 4.5 0 3.6 2.6 6 6 6z"/>',
    lock: '<rect x="5" y="10.5" width="14" height="10" rx="2"/><path d="M8.5 10.5V7.5a3.5 3.5 0 0 1 7 0v3"/>',
    unlock: '<rect x="5" y="10.5" width="14" height="10" rx="2"/><path d="M8.5 10.5V7.5a3.5 3.5 0 0 1 6.7-1.5"/>',
    headphones: '<path d="M4.5 15v-3a7.5 7.5 0 0 1 15 0v3"/><rect x="3" y="14" width="4" height="6" rx="1.5"/><rect x="17" y="14" width="4" height="6" rx="1.5"/>',
    target: '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="4.5"/><circle cx="12" cy="12" r="1.2"/>',
    calendar: '<rect x="3.5" y="5" width="17" height="15.5" rx="2"/><path d="M3.5 9.5h17M8 3v4M16 3v4"/>',
    cards: '<rect x="3.5" y="6" width="12" height="15" rx="2"/><path d="M8 3.5h10a2 2 0 0 1 2 2V17"/><path d="M7 10.5h4M7 14h4"/>',
    repeat: '<path d="M4 9.5a5.5 5.5 0 0 1 9.4-3.9L16 8.5M16 3.5v5h-5"/><path d="M20 14.5a5.5 5.5 0 0 1-9.4 3.9L8 15.5M8 20.5v-5h5"/>',
    pen: '<path d="m14.5 5.5 4 4L8 20H4v-4z"/><path d="m12.5 7.5 4 4"/>',
    write: '<path d="M4 20.5h16"/><path d="M6 16.5 16.5 6a2.1 2.1 0 0 1 3 3L9 19.5l-4 1z"/>',
    bulb: '<path d="M9 18h6M10 21h4"/><path d="M12 3a6 6 0 0 1 3.5 10.9c-.6.5-1 1.2-1 2H9.5c0-.8-.4-1.5-1-2A6 6 0 0 1 12 3z"/>',
    clipboard: '<rect x="5" y="5" width="14" height="16" rx="2"/><path d="M9 5a3 3 0 0 1 6 0M9 10h6M9 14h6M9 18h3"/>',
    file: '<path d="M14 3H7a1.5 1.5 0 0 0-1.5 1.5v15A1.5 1.5 0 0 0 7 21h10a1.5 1.5 0 0 0 1.5-1.5V7.5z"/><path d="M14 3v4.5h4.5M8.5 13h7M8.5 16.5h4"/>',
    speaker: '<path d="M4 9.5h3.5L12 5.5v13L7.5 14.5H4z"/><path d="M15.5 9.5a4 4 0 0 1 0 5M18 7.5a7 7 0 0 1 0 9"/>',
    star: '<path d="m12 3.5 2.6 5.4 5.9.8-4.3 4.1 1 5.9-5.2-2.8-5.2 2.8 1-5.9-4.3-4.1 5.9-.8z"/>',
    snow: '<path d="M12 2.5v19M4 7l16 10M20 7 4 17"/><path d="m9.5 4.5 2.5 2 2.5-2M9.5 19.5l2.5-2 2.5 2M4.5 11.5l3-.8.8-3M19.5 12.5l-3 .8-.8 3M18.5 9.2l-3-.8-.8-3M5.5 14.8l3 .8.8 3"/>',
    timer: '<circle cx="12" cy="13.5" r="7.5"/><path d="M12 9.5v4l2.5 2M9.5 2.5h5M12 2.5V6"/>',
    link: '<path d="M10 13.8a4.5 4.5 0 0 0 6.4 0l2.6-2.6a4.5 4.5 0 0 0-6.4-6.4l-1.3 1.3"/><path d="M14 10.2a4.5 4.5 0 0 0-6.4 0L5 12.8a4.5 4.5 0 0 0 6.4 6.4l1.3-1.3"/>',
    download: '<path d="M12 3.5v11M7.5 10.5 12 15l4.5-4.5M4.5 19.5h15"/>',
    door: '<path d="M14.5 3.5 6 5v14l8.5 1.5z"/><path d="M14.5 3.5h3v17h-3M11 12.2v1.6"/>',
    globe: '<circle cx="12" cy="12" r="8.5"/><path d="M3.5 12h17M12 3.5c2.5 2.4 3.7 5.2 3.7 8.5S14.5 18.1 12 20.5c-2.5-2.4-3.7-5.2-3.7-8.5S9.5 5.9 12 3.5z"/>',
    sparkle: '<path d="M12 3.5 13.8 9 19.5 10.8 13.8 12.6 12 18.2 10.2 12.6 4.5 10.8 10.2 9z"/><path d="M18.5 16.5l.9 2.1 2.1.9-2.1.9-.9 2.1-.9-2.1-2.1-.9 2.1-.9z"/>',
    party: '<path d="M4 20.5 9 6l9.5 9.5z"/><path d="M14 8.5c1-1.5 3-1.5 4.5-.5M15.5 4.5c0 1.5 1 2.5 2.5 2.5M19.5 11c-1.5 0-2.5 1-2.5 2.5"/>'
  };

  window.AlloIcons = P;

  window.alloIcon = function (name, cls) {
    var body = P[name];
    if (!body) return '';
    return '<svg class="' + (cls || 'inline-ico') + '" viewBox="0 0 24 24" fill="none" ' +
      'stroke="currentColor" stroke-width="1.75" stroke-linecap="round" ' +
      'stroke-linejoin="round" aria-hidden="true">' + body + '</svg>';
  };
})();
