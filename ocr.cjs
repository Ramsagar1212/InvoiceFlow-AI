const {createWorker}=require('tesseract.js');
(async()=>{
 const worker=await createWorker('eng',1,{langPath:require('path').resolve('node_modules/@tesseract.js-data/eng/4.0.0_best_int'),cacheMethod:'none'});
 try {
  for (const path of process.argv.slice(2)){
    const {data}=await worker.recognize(path);
    console.log(data.text)
  }
 } finally {await worker.terminate()}
})().catch(e=>{console.error(e); process.exit(1)})
