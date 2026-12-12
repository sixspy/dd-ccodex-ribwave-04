const { createApp, ref, onMounted } = Vue;

createApp({
  components: { ReelLane, BlockDeck, MeterRail },
  setup() {
    const token = ref(localStorage.getItem("ribwave.token") || "");
    const user = ref(null);
    const badge = ref("rib01");
    const pin = ref("rib01");
    const err = ref("");
    const busy = ref(false);
    const reels = ref([]);
    const onAir = ref([]);
    const scrap = ref([]);
    const power = ref([]);
    const coverage = ref([]);
    const preview = ref(null);
    const selectedId = ref(0);
    const form = ref({ reel_no: "JW-LIVE-01", hex_body: "", note: "" });

    function authHeaders() {
      return {
        Authorization: "Bearer " + token.value,
        "Content-Type": "application/json",
      };
    }

    async function readJson(response) {
      const text = await response.text();
      let data = null;
      if (text) {
        try { data = JSON.parse(text); } catch (error) { data = null; }
      }
      if (!response.ok) {
        const detail = data && data.detail;
        const message = typeof detail === "string" ? detail : text || "请求没有完成";
        throw new Error(message);
      }
      return data;
    }

    async function api(path, options) {
      const response = await fetch(path, {
        ...(options || {}),
        headers: { ...authHeaders(), ...((options && options.headers) || {}) },
      });
      return readJson(response);
    }

    async function refresh() {
      if (!token.value) return;
      user.value = await api("/api/studio/me");
      reels.value = await api("/api/studio/reels");
      onAir.value = await api("/api/studio/on-air");
      scrap.value = await api("/api/studio/scrap");
      power.value = await api("/api/studio/power");
      coverage.value = await api("/api/studio/coverage");
    }

    async function doLogin() {
      err.value = "";
      busy.value = true;
      try {
        const data = await readJson(await fetch("/api/studio/login", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ badge: badge.value, pin: pin.value }),
        }));
        token.value = data.token;
        localStorage.setItem("ribwave.token", data.token);
        await refresh();
        if (reels.value.length) pick(reels.value[0]);
      } catch (error) {
        err.value = error.message || "登录没有完成";
      } finally {
        busy.value = false;
      }
    }

    function logout() {
      token.value = "";
      user.value = null;
      localStorage.removeItem("ribwave.token");
    }

    async function decodeHex(hexBody) {
      preview.value = await api("/api/studio/decode", {
        method: "POST",
        body: JSON.stringify({ hex_body: hexBody }),
      });
    }

    async function pick(row) {
      selectedId.value = row.id;
      form.value = {
        reel_no: row.reel_no,
        hex_body: row.hex_body,
        note: row.note || "",
      };
      try {
        await decodeHex(row.hex_body);
      } catch (error) {
        err.value = error.message || "解码没有完成";
      }
    }

    async function decode() {
      err.value = "";
      busy.value = true;
      try {
        await decodeHex(form.value.hex_body);
      } catch (error) {
        err.value = error.message || "解码没有完成";
      } finally {
        busy.value = false;
      }
    }

    async function push() {
      err.value = "";
      busy.value = true;
      try {
        const result = await api("/api/studio/push", {
          method: "POST",
          body: JSON.stringify(form.value),
        });
        preview.value = result.preview;
        await refresh();
        const found = reels.value.find((row) => row.reel_no === form.value.reel_no);
        if (found) selectedId.value = found.id;
      } catch (error) {
        err.value = error.message || "推进没有完成";
      } finally {
        busy.value = false;
      }
    }

    onMounted(async () => {
      if (!token.value) return;
      try {
        await refresh();
        if (reels.value.length) await pick(reels.value[0]);
      } catch (error) {
        logout();
      }
    });

    return {
      token, user, badge, pin, err, busy, reels, onAir, scrap, power, coverage,
      preview, selectedId, form, doLogin, logout, pick, decode, push,
    };
  },
  template: `
    <div v-if="!user" class="gate">
      <form class="gate-card" @submit.prevent="doLogin">
        <p class="eyebrow">RIBWAVE</p>
        <h1>江岸发射台</h1>
        <p class="lede">单屏机房：左带轴时间线 · 中组块作曲 · 右功率针/在播/废组。没有五页签。</p>
        <label>工号</label>
        <input v-model="badge" autocomplete="username" />
        <label>口令</label>
        <input v-model="pin" type="password" autocomplete="current-password" />
        <p class="err">{{ err }}</p>
        <button class="primary" type="submit" :disabled="busy">进入机房</button>
      </form>
    </div>
    <div v-else class="desk desk-tri">
      <header class="topbar">
        <div class="brand">
          <strong>江岸发射台</strong>
          <span>{{ user.desk }} · {{ user.display_name }} · 三栏同屏</span>
        </div>
        <div class="row">
          <span class="err">{{ err }}</span>
          <span class="who">{{ user.badge }}</span>
          <button class="ghost" type="button" @click="logout">交班</button>
        </div>
      </header>
      <main class="stage tri">
        <reel-lane :reels="reels" :selected-id="selectedId" @pick="pick"></reel-lane>
        <block-deck
          heading="组块作曲台"
          :form="form"
          :preview="preview"
          :busy="busy"
          :show-blocks="true"
          @decode="decode"
          @push="push"
        ></block-deck>
        <meter-rail :power="power" :on-air="onAir" :scrap="scrap" :coverage="coverage"></meter-rail>
      </main>
    </div>
  `,
}).mount("#app");
