// Runs an Alankar program, built for WebAssembly, as an AWS Lambda function (Node.js 22). Packed by Alankar, with the
// program (program.wasm) and Alankar's WASI shim (alankar.cjs), into name.function.zip.
//
// The event is {bucket, key}: a cloud file, read here in the cloud with the function's own role (it may only read
// Alankar's files); or {text}: text sent with the request. The program is given the text as the first word typed
// after its name (and the file's name as the second), and what it shows comes back: {output, problem, code}.
// Nothing is kept between runs, and nothing is written anywhere.

import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const { run } = require('./alankar.cjs');
const program = readFileSync(new URL('./program.wasm', import.meta.url));

let s3 = null;

async function fileText(bucket, key) {
  const { S3Client, GetObjectCommand } = await import('@aws-sdk/client-s3');  // (part of Lambda's Node.js runtime)
  s3 = s3 || new S3Client({});
  const got = await s3.send(new GetObjectCommand({ Bucket: bucket, Key: key }));
  return await got.Body.transformToString('utf-8');
}

export const handler = async (event) => {
  let text = typeof event.text === 'string' ? event.text : '';
  let name = typeof event.name === 'string' ? event.name : '';
  if (event.bucket && event.key) {
    text = await fileText(event.bucket, event.key);
    name = event.key;
  }
  let output = '', problem = '';
  const code = await run(program, {
    write(said, isProblem) { if (isProblem) problem += said; else output += said; },
    ask() { return null; },  // (there is nobody to ask in the cloud)
    args: ['function', text, name],
  });
  return { output, problem, code };
};
