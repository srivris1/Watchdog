// Record path arguments, never buffers, options, commands or return values.
const fs = require('node:fs');
const path = require('node:path');
const {fileURLToPath} = require('node:url');
const folder = process.env.WD_AUDIT_DIR;
if (folder) {
  const supervisor = Number(process.env.WD_RUNTIME_PID || 0);
  process.env.WD_RUNTIME_PID = String(process.pid);
  const fd = fs.openSync(path.join(folder, process.pid + '.log'), 'a', 0o600);
  const write = fs.writeSync;
  function record(op, p) {
    try {
      if (p instanceof URL) p = fileURLToPath(p);
      if (Buffer.isBuffer(p)) p = p.toString();
      if (typeof p !== 'string') return;
      write(fd, JSON.stringify([Date.now()/1000,process.pid,process.ppid,'node',op,path.resolve(p),supervisor])+'\n');
    } catch { /* preserve agent behavior */ }
  }
  for (const api of [fs, fs.promises]) {
    for (const name of ['open','readFile','writeFile','appendFile','unlink','rm','rmdir','rename',
                       'copyFile','createReadStream','createWriteStream','truncate']) {
      for (const suffix of ['', 'Sync']) {
        const method = name + suffix, original = api[method];
        if (!original) continue;
        api[method] = new Proxy(original, {apply(fn,self,args) {
          let op = 'write';
          if (['readFile','createReadStream','copyFile'].includes(name)) op='read';
          if (['unlink','rm','rmdir'].includes(name)) op='delete';
          if (name==='rename') op='rename';
          if (name==='open') {
            const f=args[1];
            op=(typeof f==='number' ? f & 3 : /[wa+]/.test(f || 'r')) ? 'write':'read';
          }
          record(op,args[0]);
          if (name==='rename' || name==='copyFile') record('write',args[1]);
          return Reflect.apply(fn,self,args);
        }});
      }
    }
  }
  require('node:module').syncBuiltinESMExports();
}
