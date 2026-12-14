"""Interactive DOT viewer with client-side zoom and pan."""
import streamlit as st


_VIEWER = st.components.v2.component(
    'computation_graph_viewer',
    html='''<div class="toolbar">
      <button class="out" aria-label="Zoom out">−</button>
      <button class="in" aria-label="Zoom in">+</button>
      <button class="reset">Reset view</button>
      <span class="level">100%</span>
      <span>Scroll to zoom · Drag to pan</span>
    </div><div class="status" role="status">Loading graph…</div>
    <div class="viewport" tabindex="0" aria-label="Computation graph"></div>''',
    css='''
    .toolbar {display:flex;align-items:center;gap:12px;flex-wrap:wrap;
      color:var(--st-text-color);font:14px sans-serif;padding:8px 0;}
    button {cursor:pointer;padding:6px 12px;border-radius:6px;
      border:1px solid var(--st-border-color, #ccc);
      background:var(--st-secondary-background-color);color:var(--st-text-color);}
    .viewport {height:570px;overflow:hidden;touch-action:none;cursor:grab;
      border:1px solid var(--st-border-color, #ccc);border-radius:8px;}
    .viewport svg {display:block;width:100%;height:100%;}
    .status {font:14px sans-serif;color:var(--st-text-color);}
    ''',
    js=r'''
    export default async function({data, parentElement}) {
      const root = parentElement;
      const viewport = root.querySelector('.viewport');
      const status = root.querySelector('.status');
      const token = {};
      viewport.renderToken = token;
      let svg, initial, box, pointer;
      const level = root.querySelector('.level');
      function update() {
        svg.setAttribute('viewBox', `${box.x} ${box.y} ${box.w} ${box.h}`);
        level.textContent = Math.round(initial.w / box.w * 100) + '%';
      }
      function zoom(factor, point) {
        if (!svg) return;
        const scale = Math.max(0.25, Math.min(8, initial.w / box.w * factor));
        const ratio = initial.w / scale / box.w;
        const center = point || {x:box.x + box.w/2, y:box.y + box.h/2};
        box = {x:center.x + (box.x-center.x)*ratio,
               y:center.y + (box.y-center.y)*ratio,
               w:box.w*ratio, h:box.h*ratio};
        update();
      }
      function coordinates(event) {
        return new DOMPoint(event.clientX,event.clientY)
          .matrixTransform(svg.getScreenCTM().inverse());
      }
      root.querySelector('.in').onclick = () => zoom(1.25);
      root.querySelector('.out').onclick = () => zoom(0.8);
      root.querySelector('.reset').onclick = () => {
        if (svg) {box={...initial};update();}
      };
      viewport.onwheel = event => {
        if (!svg) return;
        event.preventDefault();
        zoom(Math.exp(-event.deltaY*0.002), coordinates(event));
      };
      viewport.onpointerdown = event => {
        if (!svg || event.button !== 0) return;
        pointer = coordinates(event);
        viewport.setPointerCapture(event.pointerId);
        viewport.style.cursor='grabbing';
      };
      viewport.onpointermove = event => {
        if (!pointer || !svg) return;
        const next = coordinates(event);
        box.x += pointer.x-next.x; box.y += pointer.y-next.y;
        update();
      };
      viewport.onpointerup = viewport.onpointercancel = () => {
        pointer=null; viewport.style.cursor='grab';
      };
      viewport.onkeydown = event => {
        if (['+', '=', '-', '0'].includes(event.key)) {
          event.preventDefault();
          if (event.key==='0') root.querySelector('.reset').click();
          else zoom(event.key==='-' ? 0.8 : 1.25);
        }
      };
      try {
        const {instance} = await import('https://cdn.jsdelivr.net/npm/@viz-js/viz@3.31.0/dist/viz.js');
        const viz = await instance();
        if (viewport.renderToken !== token) return;
        svg = viz.renderSVGElement(data.dot);
        // Graph text can come from uploaded source: disallow active SVG content.
        svg.querySelectorAll('script,foreignObject,image,a').forEach(el=>el.remove());
        svg.querySelectorAll('*').forEach(el=>{
          for (const attr of [...el.attributes]) {
            if (/^on/i.test(attr.name) || /href$/i.test(attr.name)) el.removeAttribute(attr.name);
          }
        });
        viewport.replaceChildren(svg);
        const v=svg.viewBox.baseVal;
        initial={x:v.x,y:v.y,w:v.width,h:v.height};
        box={...initial}; update();
        status.textContent='';
      } catch(error) {
        if (viewport.renderToken !== token) return;
        status.textContent='Interactive graph unavailable. Refresh the page to try again.';
      }
      return () => {viewport.renderToken=null;};
    }
    ''',
)


def render_graph(dot, *, key, alt):
    """Display the interactive graph."""
    _VIEWER(data={'dot': dot}, key=key, width='stretch', height=650)
