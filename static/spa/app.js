import{createApp as r}from"/static/base/melodiJS/index.js";import{router as n}from"./router.js";import{store as u}from"./store.js";function o(){const t=document.getElementById("query-app");if(!t)return;const e=r({template:`
      <div class="melodi-query-spa">
        <router-view></router-view>
      </div>
    `});e.use(n),e.use(u),e.mount(t)}document.readyState==="loading"?document.addEventListener("DOMContentLoaded",o):setTimeout(o,0);
//# sourceMappingURL=app.js.map
