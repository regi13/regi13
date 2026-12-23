const http=require('http'),fs=require('fs'),path=require('path'),{spawn}=require('child_process');
const {chromium}=require('playwright');
const root=__dirname;const [,,page_='scene.html',out='out.mp4',dur='11',fps='30',only]=process.argv;
const types={'.html':'text/html','.js':'text/javascript','.woff2':'font/woff2'};
const srv=http.createServer((q,r)=>{const f=path.join(root,decodeURIComponent(q.url.split('?')[0]));
  fs.readFile(f,(e,d)=>{if(e){r.writeHead(404);return r.end()}r.writeHead(200,{'Content-Type':types[path.extname(f)]||'application/octet-stream'});r.end(d)})});
srv.listen(0,async()=>{
  const port=srv.address().port;
  const b=await chromium.launch({args:['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader']});
  const p=await b.newPage({viewport:{width:1920,height:1080},deviceScaleFactor:1});
  p.on('console',m=>console.log('page:',m.text()));p.on('pageerror',e=>console.log('ERR',e.message));
  await p.goto(`http://localhost:${port}/${page_}`);await p.waitForFunction('window.ready===true',null,{timeout:60000});
  if(only){for(const t of only.split(',')){await p.evaluate(t=>renderAt(+t),t);await p.screenshot({path:path.join(root,`still_${t}.png`)});}
    await b.close();srv.close();return;}
  const N=Math.round(+dur*+fps);
  const ff=spawn('ffmpeg',['-y','-f','image2pipe','-framerate',fps,'-i','-','-c:v','libx264','-preset','slow','-crf','16','-pix_fmt','yuv420p',path.join(root,out)],{stdio:['pipe','ignore','inherit']});
  for(let i=0;i<N;i++){await p.evaluate(t=>renderAt(t),i/+fps);
    const buf=await p.screenshot({type:'png'});if(!ff.stdin.write(buf))await new Promise(r=>ff.stdin.once('drain',r));
    if(i%30===0)console.log('frame',i,'/',N);}
  ff.stdin.end();await new Promise(r=>ff.on('close',r));await b.close();srv.close();console.log('done');
});
