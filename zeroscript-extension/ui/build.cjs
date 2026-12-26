/* SPDX-License-Identifier: GPL-3.0-or-later */
const path = require('path');
const fs = require('fs');
const esbuild = require('esbuild');
const workspace = path.resolve(__dirname, '../../app_ui');
const logo = 'data:image/svg+xml;base64,' + fs.readFileSync(path.join(__dirname, 'brand.svg')).toString('base64');
for (const [entry, output] of [[path.join(__dirname, 'composer.jsx'), path.join(__dirname, 'composer.js')], [path.join(workspace, 'workspace.jsx'), path.join(workspace, 'app.js')]]) esbuild.buildSync({
  entryPoints: [entry],
  outfile: output,
  nodePaths: [path.join(__dirname, 'node_modules'), ...((process.env.NODE_PATH || '').split(path.delimiter).filter(Boolean))],
  bundle: true,
  minify: true,
  format: 'iife',
  target: 'chrome110',
  define: { 'process.env.NODE_ENV': '"production"', ZS_BRAND_DATA: JSON.stringify(logo) },
  legalComments: 'linked'
});
// Serve the React shell & logo bundle before its controller through /app.js.
const logosPath = path.join(workspace, 'logos.js');
if (fs.existsSync(logosPath)) {
  fs.appendFileSync(path.join(workspace, 'app.js'), '\n;\n' + fs.readFileSync(logosPath, 'utf8'));
}
fs.appendFileSync(path.join(workspace, 'app.js'), '\n;\n' + esbuild.transformSync(fs.readFileSync(path.join(workspace, 'app-controller.js'), 'utf8'), { loader: 'ts', target: 'chrome110', minify: true }).code);
const font = 'data:font/woff2;base64,' + fs.readFileSync(path.join(__dirname, 'inter-latin.woff2')).toString('base64');
const refinedCss = fs.readFileSync(path.join(workspace, 'workspace.css'), 'utf8').replace("url('/ui-font.woff2')", `url('${font}')`);
fs.writeFileSync(path.join(workspace, 'styles.css'), esbuild.transformSync(fs.readFileSync(path.join(workspace, 'base.styles.css'), 'utf8') + '\n' + refinedCss, { loader: 'css', minify: true }).code);
