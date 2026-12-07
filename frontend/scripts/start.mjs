import {spawn} from 'node:child_process';
import {cpSync,existsSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import path from 'node:path';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const server=path.join(root,'.next','standalone','server.js');
if(!existsSync(server)){console.error('Build missing. Run npm run build first.');process.exit(1);}
cpSync(path.join(root,'.next','static'),path.join(root,'.next','standalone','.next','static'),{recursive:true});
cpSync(path.join(root,'public'),path.join(root,'.next','standalone','public'),{recursive:true});
// The standalone server does not load .env.local from the source tree.
const envFile=path.join(root,'.env.local');if(existsSync(envFile))process.loadEnvFile(envFile);
const child=spawn(process.execPath,[server],{cwd:root,stdio:'inherit',env:{...process.env,HOSTNAME:process.env.HOSTNAME_OVERRIDE||'127.0.0.1',PORT:process.env.PORT||'3000'}});
for(const signal of ['SIGINT','SIGTERM'])process.on(signal,()=>child.kill(signal));
child.on('exit',code=>process.exit(code??1));
