# Your logo

Place your logo here as **logo.png** (prefer a transparent PNG).

Full path: `C:\Customer\REAL\QBO\frontend\public\branding\logo.png`

The logo is fitted inside its available space with its original proportions. It will not be cropped or stretched. AccuVelocity and Bank Reconciliation remain beside it, so a symbol or compact logo works best.

Alternatively replace **logo.svg** and leave logo.png absent. The existing SVG is the fallback while no PNG is supplied.

After replacing it, run `npm --prefix frontend run build` for the bundled app and refresh your browser. During frontend development, restart `npm run dev` when changing which logo filename exists, then refresh. The build chooses an existing PNG/JPG/JPEG/WebP before the SVG fallback. The browser-tab icon is separate: `frontend/public/favicon.svg`.
