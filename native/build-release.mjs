import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {spawnSync} from 'node:child_process';
import {createRequire} from 'node:module';
const native=path.dirname(fileURLToPath(import.meta.url));
const root=path.dirname(native);
const output=path.resolve(process.argv[2]||path.join(root,'release','ZeroScript'));
const dependencies=process.env.ZS_NODE_MODULES||path.join(native,'frontend/node_modules');
const require=createRequire(path.join(dependencies,'../package.json'));
const esbuild=require('esbuild');
function run(exe,args,cwd=native){const p=spawnSync(exe,args,{cwd,stdio:'inherit',windowsHide:true});if(p.status!==0)throw Error(`${exe} failed with status ${p.status}`)}
if(!process.argv.includes('--package-only')){
 run(process.execPath,[path.join(native,'build-original-ui.mjs')]);
 run('cargo',['build','--release','--locked']);
}
fs.mkdirSync(output,{recursive:true});
fs.copyFileSync(path.join(process.env.CARGO_TARGET_DIR||path.join(native,'target'),'release/zeroscript.exe'),path.join(output,'ZeroScript.exe'));
const source=path.join(root,'zeroscript-extension');const destination=path.join(output,'zeroscript-extension');
const manifest=JSON.parse(fs.readFileSync(path.join(source,'manifest.json'),'utf8'));
for(const group of manifest.web_accessible_resources||[])group.resources=group.resources.filter(r=>r!=='ui/brand.png');
const files=new Set(['manifest.json','popup.html','popup.js','icon.png','background.js','ui/INTER-LICENSE.txt','ui/THIRD-PARTY-LICENSES.txt']);
for(const entry of manifest.content_scripts)for(const file of [...entry.js,...(entry.css||[])])files.add(file);
for(const entry of manifest.web_accessible_resources||[])for(const file of entry.resources)files.add(file);
const logo='data:image/svg+xml;base64,'+fs.readFileSync(path.join(source,'ui/brand.svg')).toString('base64');
for(const file of files){
 const dest=path.join(destination,file);fs.mkdirSync(path.dirname(dest),{recursive:true});
 if(file==='manifest.json'){fs.writeFileSync(dest,JSON.stringify(manifest,null,2)+'\n');continue}
 if(file==='ui/composer.js'){
  esbuild.buildSync({entryPoints:[path.join(native,'extension-src/ui/composer.tsx')],outfile:dest,bundle:true,minify:true,format:'iife',target:'chrome110',nodePaths:[dependencies],define:{'process.env.NODE_ENV':'"production"',ZS_BRAND_DATA:JSON.stringify(logo)},legalComments:'linked'});continue;
 }
 if(file.endsWith('.js')){const ts=path.join(native,'extension-src',file.replace(/\.js$/,'.ts'));fs.writeFileSync(dest,esbuild.transformSync(fs.readFileSync(ts,'utf8'),{loader:'ts',target:'chrome110',minify:true,legalComments:'inline'}).code);continue}
 if(file.endsWith('.css')){fs.writeFileSync(dest,esbuild.transformSync(fs.readFileSync(path.join(source,file),'utf8'),{loader:'css',minify:true}).code);continue}
 fs.copyFileSync(path.join(source,file),dest);
}
for(const dir of ['skills'])fs.cpSync(path.join(root,dir),path.join(output,dir),{recursive:true});
for(const file of ['LICENSE','app_settings.json','project_memory.json'])if(fs.existsSync(path.join(root,file)))fs.copyFileSync(path.join(root,file),path.join(output,file));
const config=JSON.parse(fs.readFileSync(path.join(root,'config.json'),'utf8'));if(config.mcpServers?.roblox?.command?.endsWith('launch_studio_mcp.py'))config.mcpServers.roblox.command='roblox-studio';
fs.writeFileSync(path.join(output,'config.json'),JSON.stringify(config,null,2));
fs.copyFileSync(path.join(native,'RELEASE-NOTES.md'),path.join(output,'README.md'));
const sizes=[];function walk(dir){for(const entry of fs.readdirSync(dir,{withFileTypes:true})){const file=path.join(dir,entry.name);if(entry.isDirectory())walk(file);else sizes.push({file:path.relative(output,file),bytes:fs.statSync(file).size})}}walk(output);
const total=sizes.reduce((n,f)=>n+f.bytes,0);const report={executableBytes:fs.statSync(path.join(output,'ZeroScript.exe')).size,releaseBytes:total,budgetBytes:10000000,files:sizes};
fs.writeFileSync(path.join(output,'size-report.json'),JSON.stringify(report,null,2));
console.log(JSON.stringify({executableBytes:report.executableBytes,releaseBytes:total,budgetBytes:report.budgetBytes}));
if(total>report.budgetBytes)throw Error('Release exceeds the 10 MB size budget');
