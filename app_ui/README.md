# React workspace shell

`workspace.jsx` renders the sidebar, navigation, and header using React and Motion. `shell-layout.json` supplies the declarative layout. `app-controller.js` owns local API requests, status, forms, and feature panels. `base.styles.css` and `workspace.css` are authored stylesheets.

The build packages the React shell first and the controller second into `app.js`. It merges both stylesheets and embeds the local font into `styles.css`. The supplied logo is embedded as a data URL. The page therefore requires only the original `/app.js` and `/styles.css` routes, including when either launcher reuses a Python server started before the UI update. `index.html` also includes sidebar and header fallback markup.

The original logo is preserved byte-for-byte in `brand.png`. `brand.svg` embeds that same image with a luminance mask, making the black background transparent without redrawing its geometry. The same asset is used in the extension.

Rebuild both UI bundles with `npm ci` then `npm run build` from `../zeroscript-extension/ui`. Commit generated `app.js`, `styles.css`, `composer.js`, and license notices with source changes. Reopen the app from either launcher after UI updates.

Verification ran against the existing server at port 17614, rather than only a mock server: the React sidebar and header appeared, navigation worked, all assets loaded without HTTP failures, and no page errors occurred. A second browser page blocked JavaScript to verify the fallback remains visible. Both launchers were checked to resolve the same project app.py. The source logo was verified byte-for-byte in all three copies, and the rendered SVG had transparent pixels with zero opaque black pixels.
