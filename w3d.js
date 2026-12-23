// [UI-020] w3d.js: turns a watch photo by hand on its product page.
// IN:     <div data-w3d="/w3d/ID/" data-v="hash"> around the page's own <picture>, written by gen_product_pages.py
//         for every unsold watch that has a folder in /w3d/.
// OUT:    a canvas over the photo; the photo stays as first paint and as fallback.
/* A product photo on real geometry: at rest it is the photo, by hand it turns a few degrees each way.

   Page: <div data-w3d="/w3d/ID/"><picture><img src="photo" alt="..."></picture></div> and this file with defer.
   The element is a square with nothing else in it and is positioned by the page. The canvas lies exactly over it.
   data-v="3" adds ?v=3 to the three file addresses, for hosts that cache files for long.
   Classes set on the element: w3d-on while the watch is shown, w3d-used after the first drag or arrow key.
   Needs: WebGL, DecompressionStream, and connect-src and img-src 'self' for the three files in the folder
   (photo.webp, under.webp, mesh.bin). Whatever is missing, the <img> simply stays.
   New watch: put its three files in a folder of their own and point data-w3d at it. Limits and light are in mesh.bin. */
(function () {
  'use strict';
  var MAXY = 18, MAXP = 10, IDLE = 12, RAD = Math.PI / 180;
  var calm = matchMedia('(prefers-reduced-motion: reduce)');

  var VS = 'attribute vec3 aP,aN,aC;attribute vec4 aM;' +
    'uniform mat3 uR;uniform vec3 uPiv,uL,uN,uD;uniform float uCam,uSh,uPos;' +
    'varying vec3 vP,vQ,vN,vC,vT;varying vec4 vM;' +
    'void main(){vec3 p=aP*uPos;' +
    // hand shadows: the hands laid flat on the dial, along the light
    'if(uSh>0.){p-=uL*(dot(p-uD,uN)-.0012)/dot(uL,uN);}' +
    'vec3 q=uR*(p-uPiv)+uPiv;vP=p;vQ=q;vN=aN;vC=aC;vM=vec4(aM.x*4.25,aM.yzw);vT=vec3(p.xy*uCam,uCam-p.z);' +
    'float w=uCam-q.z;gl_Position=vec4(q.xy*uCam,((2.*uCam+.4)*w-2.*(uCam-1.3)*(uCam+1.7))/3.,w);}';

  var FS = '#ifdef GL_FRAGMENT_PRECISION_HIGH\nprecision highp float;\n#else\nprecision mediump float;\n#endif\n' +
    'uniform sampler2D uT,uU;uniform mat3 uR;uniform vec3 uN,uD,uOff;uniform float uCam,uSh,uDr,uPx,uBl;uniform vec4 uLook;' +
    'varying vec3 vP,vQ,vN,vC,vT;varying vec4 vM;' +
    'float bx(float v,float c,float h,float w){return smoothstep(h+w,h-w,abs(v-c));}' +
    // the studio: a big soft light on the left, a narrow one on the right, one overhead, dark floor
    'float env(vec3 r,float w){return .56+.22*r.y+.42*bx(r.x,-.40,.10,w)*bx(r.y,.15,.55,.4)+.40*bx(r.x,.52,.06,w)-.14*smoothstep(.5,.95,abs(r.x))+.40*bx(r.y,.62,.12,w)-.20*smoothstep(-.1,-.7,r.y);}' +
    'float glint(vec3 r){return bx(r.x,-.50,.10,.10)*bx(r.y,.1,.5,.3)+.9*bx(r.x,.60,.03,.07)+.6*bx(r.y,.70,.05,.10);}' +
    'float win(vec3 r){float u=r.x*.95+r.y*.30,v=r.y;' +
    'float a=bx(u,-.46,.12,.012)*(.35+.65*smoothstep(-.7,.5,v));' +
    'float b=bx(u,.48,.07,.012)+.5*bx(u,.62,.025,.012);return a+.8*b*(.35+.65*smoothstep(-.7,.5,v));}' +
    'void main(){' +
    'if(uSh>0.){gl_FragColor=vec4(0.,0.,0.,uSh);return;}' +
    'vec2 uv=vec2(.5+.5*vT.x/vT.z,.5-.5*vT.y/vT.z);' +
    'vec3 V0=normalize(vec3(0.,0.,uCam)-vP),V=normalize(vec3(0.,0.,uCam)-vQ),n0=normalize(vN);float k=vM.x;' +
    'if(k>2.5){float e=smoothstep(.95,1.,vC.x);vec3 d=(vP-uD)/uDr;n0=normalize(vec3((.1+.6*e)*d.xy,1.));vec3 r0=reflect(-V0,n0),r=reflect(-V,normalize(uR*n0));' +
    'float a=max(0.,win(r)-win(r0))*uLook.x*(1.-e)+e*max(0.,glint(r)-glint(r0))*.55;' +
    'gl_FragColor=vec4(mix(vec3(.90,.95,1.),vec3(1.),e)*a,a);return;}' +
    'vec3 c;if(k<.5)c=texture2D(uT,uv,vC.x*4.25*uBl-.6).rgb;else if(k<1.5)c=texture2D(uU,uv).rgb;else c=vC;' +
    'float L=dot(c,vec3(.3,.59,.11));vec3 g=vec3(0.);' +
    'if(k<1.5&&vM.w>0.){float e=1.5*uPx;vec3 W=vec3(.3,.59,.11);' +
    'g=vec3(dot(texture2D(uT,uv+vec2(e,0.)).rgb-texture2D(uT,uv-vec2(e,0.)).rgb,W),dot(texture2D(uT,uv-vec2(0.,e)).rgb-texture2D(uT,uv+vec2(0.,e)).rgb,W),0.);' +
    'g=-g*vM.w*1.6;}' +
    'n0=normalize(n0+g);vec3 n=uR*n0,r0=reflect(-V0,n0),r=reflect(-V,n);' +
    'float w=mix(.42,.14,vM.z),q=pow(env(r,w)/env(r0,w),.85);q=mix(1.,q,vM.y);' +
    // brighten without clipping, darken plainly; exactly 1 at rest
    'vec3 o=q>1.?c+(1.-c)*(1.-exp(-(q-1.)*c*1.5)):c*q;' +
    'vec3 tint=mix(vec3(1.),c/max(max(c.r,max(c.g,c.b)),.04),smoothstep(.02,.3,L));' +
    'float s=glint(r)-glint(r0);' +
    'if(vM.y<.005&&k<1.5){' + // the dial: flat, only its bright metal catches the light; the bezel throws a little shade on it
    's*=smoothstep(.45,.8,L)*1.2;vec3 d=vP-uD;float R=length(d)/uDr,A=smoothstep(.86,1.03,length(d+uOff)/uDr)-smoothstep(.86,1.03,R);o*=(1.-uLook.w*max(A,0.))*(1.-uLook.z*smoothstep(0.,.55,length(r-r0)));' +
    'if(uLook.y>0.){vec3 h=normalize(r-r0+vec3(1e-4,0.,0.));float t=dot(normalize(d+1e-5),h),u=length(r-r0);o+=uLook.y*pow(abs(t),14.)*smoothstep(0.,.35,u)*R*(1.-.4*R);}}' +
    'o+=(1.-o)*tint*max(s,0.)*vM.z*(k>1.5?.9:.75)-c*max(-s,0.)*vM.z*.12;' +
    'gl_FragColor=vec4(o,1.);}';

  // soft shadow on the floor under the watch
  var VF = 'attribute vec2 aQ;uniform vec4 uB;varying vec2 v;void main(){v=aQ;gl_Position=vec4(uB.xy+aQ*uB.zw,.999,1.);}';
  var FF = 'precision mediump float;varying vec2 v;uniform float uA;void main(){float d=dot(v,v),a=uA*(.62*exp(-d*5.)+.55*exp(-d*22.))*smoothstep(1.,.55,d);gl_FragColor=vec4(0.,0.,0.,a);}';

  function inflate(buf) {
    return new Response(new Blob([buf]).stream().pipeThrough(new DecompressionStream('deflate-raw'))).arrayBuffer();
  }
  function get(url, how) { return fetch(url).then(function (r) { if (!r.ok) throw Error(url + ' ' + r.status); return r[how](); }); }
  function picture(url) {
    return new Promise(function (ok, no) { var i = new Image(); i.onload = function () { (i.decode ? i.decode() : Promise.resolve()).then(function () { ok(i); }, no); }; i.onerror = no; i.src = url; });
  }
  // columns of byte deltas -> typed arrays
  function unpack(ab) {
    var u = new Uint8Array(ab), hl = new DataView(ab).getUint32(0, true), h = JSON.parse(new TextDecoder().decode(u.subarray(4, 4 + hl))), o = 4 + hl, n = h.v, c, i, a;
    var vb = new ArrayBuffer(n * 20), s16 = new Int16Array(vb), b8 = new Uint8Array(vb);
    for (c = 0; c < 3; c++) { for (a = i = 0; i < n; i++) { a = (a + (u[o + c * n + i] | u[o + (3 + c) * n + i] << 8)) & 65535; s16[i * 10 + c] = a << 16 >> 16; } }
    // low bytes of x,y,z come first, then the high bytes
    o += 6 * n;
    for (c = 0; c < 10; c++, o += n) { var at = c < 3 ? 8 + c : c < 6 ? 12 + c - 3 : 16 + c - 6; for (a = i = 0; i < n; i++) { a = (a + u[o + i]) & 255; b8[i * 20 + at] = a; } }
    var m = h.f * 3, ix = new Uint16Array(m); for (a = i = 0; i < m; i++) { a = (a + (u[o + i] | u[o + m + i] << 8)) & 65535; ix[i] = a; }
    h.vb = vb; h.ix = ix; return h;
  }

  function Viewer(el) {
    var me = this, img = el.querySelector('img'), base = el.getAttribute('data-w3d'), cv, gl, H, tex, prog, floor, U, vbo, ibo, qbo;
    var yaw = 0, pit = 0, vy = 0, vp = 0, ty = 0, tp = 0, seen = false, raf = 0, last = 0, clock = 0, hold = 0, drag = null, hoverX = 0, hoverY = 0, tilt = null, dead = false, manual = false;

    function at(f) { var v = el.getAttribute('data-v'); return base + f + (v ? '?v=' + encodeURIComponent(v) : ''); }
    function shader(t, s) { var x = gl.createShader(t); gl.shaderSource(x, s); gl.compileShader(x); if (!gl.getShaderParameter(x, gl.COMPILE_STATUS) && !gl.isContextLost()) throw Error(gl.getShaderInfoLog(x)); return x; }
    function program(v, f) { var p = gl.createProgram(); gl.attachShader(p, shader(gl.VERTEX_SHADER, v)); gl.attachShader(p, shader(gl.FRAGMENT_SHADER, f)); gl.linkProgram(p); if (!gl.getProgramParameter(p, gl.LINK_STATUS) && !gl.isContextLost()) throw Error(gl.getProgramInfoLog(p)); return p; }
    function texture(i, im) {
      var t = gl.createTexture(), two = typeof WebGL2RenderingContext !== 'undefined' && gl instanceof WebGL2RenderingContext;
      gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, t); gl.pixelStorei(gl.UNPACK_COLORSPACE_CONVERSION_WEBGL, gl.NONE);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, im);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      if (two) { gl.generateMipmap(gl.TEXTURE_2D); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR); var a = gl.getExtension('EXT_texture_filter_anisotropic'); if (a) gl.texParameterf(gl.TEXTURE_2D, a.TEXTURE_MAX_ANISOTROPY_EXT, 4); }
      else gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
      return t;
    }
    function setup() {
      prog = program(VS, FS); floor = program(VF, FF); U = {};
      'uBl uPos uR uPiv uL uN uD uOff uCam uSh uDr uPx uLook uT uU'.split(' ').forEach(function (k) { U[k] = gl.getUniformLocation(prog, k); });
      floor.B = gl.getUniformLocation(floor, 'uB'); floor.A = gl.getUniformLocation(floor, 'uA'); floor.q = gl.getAttribLocation(floor, 'aQ');
      prog.a = ['aP', 'aN', 'aC', 'aM'].map(function (k) { return gl.getAttribLocation(prog, k); });
      vbo = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, vbo); gl.bufferData(gl.ARRAY_BUFFER, H.vb, gl.STATIC_DRAW);
      ibo = gl.createBuffer(); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ibo); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, H.ix, gl.STATIC_DRAW);
      qbo = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, qbo); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
      texture(0, tex[0]); texture(1, tex[1]);
    }

    function draw() {
      var dpr = Math.min(window.devicePixelRatio || 1, 2), w = Math.round(cv.clientWidth * dpr), h = Math.round(cv.clientHeight * dpr);
      if (!w || !h) return; if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; }
      var a = yaw * RAD, b = pit * RAD, ca = Math.cos(a), sa = Math.sin(a), cb = Math.cos(b), sb = Math.sin(b), L = H.look;
      // R = Rx(pitch) * Ry(yaw), column major
      var R = [ca, sb * sa, -cb * sa, 0, cb, sb, sa, -sb * ca, cb * ca];
      gl.viewport(0, 0, w, h); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT | gl.STENCIL_BUFFER_BIT);
      gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA); gl.disable(gl.DEPTH_TEST);
      gl.useProgram(floor); gl.bindBuffer(gl.ARRAY_BUFFER, qbo); prog.a.forEach(function (i) { gl.disableVertexAttribArray(i); });
      gl.enableVertexAttribArray(floor.q); gl.vertexAttribPointer(floor.q, 2, gl.FLOAT, false, 0, 0);
      var f = L.floor || [0, -.87, .42, .055, .34];
      gl.uniform4f(floor.B, f[0] + sa * .06, f[1], f[2] * (1 + .18 * Math.abs(sa)), f[3] * (1 + .6 * Math.max(0, sb))); gl.uniform1f(floor.A, f[4]); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      gl.disableVertexAttribArray(floor.q);
      gl.useProgram(prog); gl.bindBuffer(gl.ARRAY_BUFFER, vbo); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ibo);
      var A = prog.a; A.forEach(function (i) { gl.enableVertexAttribArray(i); });
      gl.vertexAttribPointer(A[0], 3, gl.SHORT, true, 20, 0); gl.vertexAttribPointer(A[1], 3, gl.BYTE, true, 20, 8); gl.vertexAttribPointer(A[2], 3, gl.UNSIGNED_BYTE, true, 20, 12); gl.vertexAttribPointer(A[3], 4, gl.UNSIGNED_BYTE, true, 20, 16);
      gl.uniformMatrix3fv(U.uR, false, R); gl.uniform3f(U.uPiv, L.px || 0, L.py || 0, L.pz === undefined ? -.12 : L.pz); gl.uniform1f(U.uCam, H.cam); gl.uniform1f(U.uPos, 32767 / H.pos); gl.uniform3fv(U.uN, H.N); gl.uniform3f(U.uD, H.dial[0], H.dial[1], H.dial[2]); gl.uniform1f(U.uDr, H.dial[3]);
      gl.uniform1f(U.uPx, 1 / 800); gl.uniform1f(U.uBl, Math.min(1, Math.hypot(yaw, pit) / 7)); gl.uniform1i(U.uT, 0); gl.uniform1i(U.uU, 1); gl.uniform4f(U.uLook, L.glass === undefined ? .3 : L.glass, L.sun || 0, L.dim || 0, L.shade || .55); gl.uniform1f(U.uSh, 0);
      // light from the upper left, seen from the watch, measured against the rest view
      var l = [-.45, .55, .7], q = [R[0] * l[0] + R[1] * l[1] + R[2] * l[2] - l[0], R[3] * l[0] + R[4] * l[1] + R[5] * l[2] - l[1], R[6] * l[0] + R[7] * l[1] + R[8] * l[2] - l[2]];
      gl.uniform3f(U.uOff, -q[0] * .11, -q[1] * .11, 0);
      gl.enable(gl.DEPTH_TEST); gl.depthFunc(gl.LEQUAL); gl.depthMask(true); gl.disable(gl.BLEND);
      gl.drawElements(gl.TRIANGLES, H.o * 3, gl.UNSIGNED_SHORT, 0);
      gl.enable(gl.BLEND); gl.depthMask(false);
      if (H.hands[1] > H.hands[0] && (Math.abs(yaw) > .15 || Math.abs(pit) > .15)) { // soft hand shadows: a few faint copies, each counted once per pixel
        gl.enable(gl.STENCIL_TEST); gl.stencilOp(gl.KEEP, gl.KEEP, gl.INCR); gl.uniform1f(U.uSh, .10);
        for (var i = 0; i < 5; i++) { gl.stencilFunc(gl.EQUAL, 0, 255); gl.clear(gl.STENCIL_BUFFER_BIT); var j = .75 + i * .25; gl.uniform3f(U.uL, q[0] * 1.5 * j, q[1] * 1.5 * j, 1); gl.drawElements(gl.TRIANGLES, (H.hands[1] - H.hands[0]) * 3, gl.UNSIGNED_SHORT, H.hands[0] * 6); }
        gl.disable(gl.STENCIL_TEST); gl.uniform1f(U.uSh, 0);
      }
      gl.drawElements(gl.TRIANGLES, (H.f - H.o) * 3, gl.UNSIGNED_SHORT, H.o * 6);
      gl.depthMask(true);
    }

    function clamp(v, m) { return Math.max(-m, Math.min(m, v)); }
    function lim(v) { var r = H.look.yaw || [-MAXY, MAXY]; return Math.max(r[0], Math.min(r[1], v)); }
    function lip(v) { return clamp(v, H.look.pitch || MAXP); }
    function tick(t) {
      raf = 0; if (dead || !seen || document.hidden) { last = 0; return; }
      var dt = last ? Math.min((t - last) / 1000, .05) : .016; last = t;
      if (!manual) {
        var gx = ty, gy = tp;
        if (!drag) {
          hold += dt;
          // idle: a slow sway that fades in after a pause and comes to rest again after half a minute
          if (!calm.matches) {
            var amp = Math.min(1, Math.max(0, hold - .6) / 2.5) * Math.min(1, Math.max(0, 34 - hold) / 4);
            if (amp > 0) clock += dt;
            var back = Math.min(1, Math.max(0, hold - .4) / 2.2); ty *= 1 - Math.min(1, dt * 1.6 * back); tp *= 1 - Math.min(1, dt * 1.6 * back);
            var hov = tilt ? tilt : [hoverX * 11, hoverY * 5];
            var sw = Math.sin(clock * .62) * IDLE, room = Math.min(1, Math.abs(lim(sw < 0 ? -90 : 90)) / MAXY);
            gx = ty + hov[0] + (hoverX || hoverY || tilt ? .25 : 1) * amp * sw * room; gy = tp + hov[1] + amp * 2.2 * Math.sin(clock * .41);
          }
        }
        gx = lim(gx); gy = lip(gy);
        // critically damped spring
        var s = drag ? 16 : 5; vy += (s * s * (gx - yaw) - 2 * s * vy) * dt; vp += (s * s * (gy - pit) - 2 * s * vp) * dt; yaw += vy * dt; pit += vp * dt;
        var still = Math.abs(gx - yaw) + Math.abs(gy - pit) + Math.abs(vy) + Math.abs(vp) < .02;
      }
      draw();
      if (!manual && !(still && (calm.matches || hold > 35) && !drag)) go();
      else last = 0;
    }
    function go() { if (!raf && seen && !dead && gl) raf = requestAnimationFrame(tick); }
    function wake() { if (hold > 30) clock = 0; hold = 0; go(); }

    function listen() {
      cv.addEventListener('pointerdown', function (e) { if (e.button) return; drag = { x: e.clientX, y: e.clientY, ty: yaw, tp: pit, touch: e.pointerType === 'touch' }; hoverX = hoverY = 0; ty = yaw; tp = pit; try { cv.setPointerCapture(e.pointerId); } catch (_) { } cv.style.cursor = 'grabbing'; el.classList.add('w3d-used'); wake(); });
      cv.addEventListener('pointermove', function (e) {
        var w = cv.clientWidth || 1;
        if (drag) { ty = lim(drag.ty + (e.clientX - drag.x) / w * 60); if (!drag.touch) tp = lip(drag.tp + (e.clientY - drag.y) / w * 40); hold = 0; go(); }
        else if (e.pointerType === 'mouse' && !calm.matches) { hoverX = (e.offsetX / w - .5) * 2; hoverY = (e.offsetY / w - .5) * 2; if (hold > 3) hold = 3; go(); }
      });
      function end() { if (!drag) return; drag = null; cv.style.cursor = 'grab'; hold = 0; go(); }
      cv.addEventListener('pointerup', end); cv.addEventListener('pointercancel', end); cv.addEventListener('lostpointercapture', end);
      cv.addEventListener('pointerleave', function () { if (!drag) { hoverX = hoverY = 0; go(); } });
      cv.addEventListener('keydown', function (e) { var d = { ArrowLeft: -6, ArrowRight: 6 }[e.key]; if (!d) return; e.preventDefault(); el.classList.add('w3d-used'); ty = lim(yaw + d); wake(); });
      // phones that report their tilt without asking (Android); others keep the sway and the drag
      if (window.DeviceOrientationEvent && !DeviceOrientationEvent.requestPermission && matchMedia('(pointer: coarse)').matches) {
        var g0 = null; addEventListener('deviceorientation', function (e) {
          if (e.gamma === null || calm.matches || !seen) return; if (!g0) g0 = [e.gamma, e.beta];
          g0[0] += (e.gamma - g0[0]) * .004; g0[1] += (e.beta - g0[1]) * .004;
          var n = [clamp((e.gamma - g0[0]) * .7, 14), clamp((e.beta - g0[1]) * .4, 6)]; if (!tilt || Math.abs(n[0] - tilt[0]) + Math.abs(n[1] - tilt[1]) > .3) { tilt = n; if (hold > 3) hold = 3; go(); }
        });
      }
      cv.addEventListener('webglcontextlost', function (e) { e.preventDefault(); dead = true; hide(); });
      cv.addEventListener('webglcontextrestored', function () { try { setup(); dead = false; draw(); show(); go(); } catch (_) { } });
      new IntersectionObserver(function (e) { seen = e[e.length - 1].isIntersecting; last = 0; if (seen) wake(); }, { threshold: .05 }).observe(el);
      document.addEventListener('visibilitychange', function () { last = 0; go(); });
      new ResizeObserver(function () { if (!dead && seen) { draw(); go(); } }).observe(cv);
      if (calm.addEventListener) calm.addEventListener('change', function () { ty = tp = 0; wake(); });
    }
    function show() { cv.style.opacity = 1; el.classList.add('w3d-on'); img.setAttribute('aria-hidden', 'true'); setTimeout(function () { if (!dead) img.style.opacity = 0; }, 380); }
    function hide() { if (cv) cv.style.opacity = 0; img.style.opacity = ''; img.removeAttribute('aria-hidden'); el.classList.remove('w3d-on'); }

    var ready = Promise.all([get(at('mesh.bin'), 'arrayBuffer').then(inflate).then(unpack), picture(at('photo.webp')), picture(at('under.webp'))]).then(function (d) {
      H = d[0]; tex = [d[1], d[2]];
      cv = document.createElement('canvas'); cv.tabIndex = 0; cv.setAttribute('role', 'img'); cv.setAttribute('aria-label', img.alt || '');
      var st = { position: 'absolute', left: 0, top: 0, width: '100%', height: '100%', maxWidth: 'none', margin: 0, opacity: 0, cursor: 'grab', touchAction: 'pan-y pinch-zoom', transition: 'opacity .35s', webkitUserSelect: 'none', userSelect: 'none', outlineOffset: '4px' };
      Object.keys(st).forEach(function (k) { cv.style[k] = st[k]; });
      var o = { alpha: true, antialias: true, stencil: true, premultipliedAlpha: true, powerPreference: 'low-power' };
      gl = cv.getContext('webgl2', o) || cv.getContext('webgl', o); if (!gl) throw Error('no webgl');
      setup(); if (getComputedStyle(el).position === 'static') el.style.position = 'relative'; el.appendChild(cv);
      draw(); if (gl.getError()) throw Error('webgl error');
      show(); listen(); return me;
    }).catch(function (e) { if (cv && cv.parentNode) cv.parentNode.removeChild(cv); hide(); gl = null; return me; });
  }

  function start() {
    var c = navigator.connection; if (!window.WebGLRenderingContext || !window.DecompressionStream || !window.IntersectionObserver || !window.ResizeObserver || (c && c.saveData)) return;
    // one watch, one context per page: the first element that asks for it
    var el = document.querySelector('[data-w3d]'); if (!el || !el.querySelector('img')) return;
    var io = new IntersectionObserver(function (es) {
      if (!es[es.length - 1].isIntersecting) return; io.disconnect(); var v = new Viewer(el);
    }, { rootMargin: '400px' });
    io.observe(el);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
