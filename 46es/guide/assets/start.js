// Starts the page. This is written into index.html itself, so it runs even when a script file does not arrive:
// a file that fails is asked for once more, then the page goes on with the stills and a button to load it again.
const root = document.documentElement;
const RETRY_MS = 1200;

/** The stills instead of the 3D view. `retry` is false when loading again cannot help (no WebGL). */
window.__showStills = (reason, retry = true) => {
  const el = (id) => document.getElementById(id);
  el('motion-loading').hidden = true;
  el('motion-canvas').hidden = true;
  el('motion-overlay').style.display = 'none';
  el('motion-fallback').hidden = false;
  if (retry) el('motion-fallback-text').textContent = '3D를 표시하지 못했다. 단계마다 있는 그림과 글로 조립할 수 있다.';
  el('btn-reload').hidden = !retry;
  document.querySelectorAll('.control-bar button, .control-bar input').forEach((control) => { control.disabled = true; });
  root.dataset.motionFallback = '1';
  if (reason) console.warn('46es motion fallback:', reason);
};
document.getElementById('btn-reload').addEventListener('click', () => location.reload());

const notLoaded = (err) => /dynamically imported module|importing a module/i.test(err?.message);

async function again(url) {
  await new Promise((resolve) => { setTimeout(resolve, RETRY_MS); });
  return import(`${url}?again=1`); // a new address: some browsers remember that the first one failed
}

async function start() {
  // steps.js stands before this script, so by now it has run or failed
  if (root.dataset.stepsReady !== '1') {
    try {
      await again('./motion/steps.js');
    } catch (err) {
      root.dataset.plain = '1'; // no step buttons: every step is open, as without JavaScript
      window.__showStills(err);
      return;
    }
  }
  try {
    await import('./motion/controller.js').catch((err) => {
      if (!notLoaded(err)) throw err;
      return again('./motion/controller.js');
    });
  } catch (err) {
    window.__showStills(err);
    if (!notLoaded(err)) reportError(err); // a fault in the code, not in the connection
  }
}

start();
