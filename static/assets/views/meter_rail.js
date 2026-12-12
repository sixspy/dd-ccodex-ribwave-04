window.MeterRail = {
  props: {
    power: { type: Array, default: () => [] },
    onAir: { type: Array, default: () => [] },
    scrap: { type: Array, default: () => [] },
    coverage: { type: Array, default: () => [] },
  },
  computed: {
    aired() {
      const seen = new Set();
      const rows = [];
      for (const slot of this.onAir) {
        const key = (slot.pi_hex || "") + ":" + slot.id;
        if (seen.has(key)) continue;
        seen.add(key);
        rows.push(slot);
      }
      return rows.slice(0, 40);
    },
    lamps() {
      return (this.coverage || []).slice();
    },
  },
  methods: {
    width(needle) {
      const ratio = Number(needle.ratio) || 0;
      return Math.max(4, Math.min(100, Math.round(ratio * 100))) + "%";
    },
    music(slot) {
      if (slot.music === 1) return "音乐";
      if (slot.music === 0) return "语音";
      return "";
    },
    lampLabel(lamp) {
      if (lamp === "green") return "完整覆盖";
      if (lamp === "amber") return "覆盖待定";
      if (lamp === "red") return "覆盖残缺";
      return "无覆盖表";
    },
  },
  template: `
    <aside class="rail stack-rail">
      <section class="rail-block">
        <header class="rail-head"><p class="eyebrow">右轨</p><h2>发射功率针</h2></header>
        <div class="rail-scroll">
          <article v-for="needle in power" :key="needle.site_code" class="needle" :class="{ hot: needle.over }">
            <header>
              <strong>{{ needle.site_name }}</strong>
              <span>{{ needle.alarm }}</span>
            </header>
            <div class="sub">{{ needle.needle_w }} / {{ needle.licensed_w }} 瓦 · 驻波 {{ needle.vswr }}</div>
            <div class="well"><span :style="{ width: width(needle) }"></span></div>
          </article>
          <p v-if="!power.length" class="empty">功率板还没有针位</p>
        </div>
      </section>
      <section class="rail-block">
        <header class="rail-head"><h2>覆盖灯</h2></header>
        <div class="rail-scroll">
          <article v-for="row in lamps" :key="row.pi_hex" class="lamp-card" :class="'lamp-' + row.lamp">
            <header>
              <strong>{{ row.pi_hex }}</strong>
              <span class="lamp-chip">{{ lampLabel(row.lamp) }}</span>
            </header>
            <div class="sub">{{ row.label }}</div>
          </article>
          <p v-if="!lamps.length" class="empty">覆盖灯还没有登记</p>
        </div>
      </section>
      <section class="rail-block">
        <header class="rail-head"><h2>在播册</h2></header>
        <div class="rail-scroll book-grid">
          <article v-for="slot in aired" :key="slot.id" class="slot-card" :class="'lamp-edge-' + (slot.af_lamp || 'off')">
            <strong>{{ slot.call_name || slot.pi_hex }} · {{ slot.group_code }}</strong>
            <span class="sub">{{ slot.encoder_lane }} · {{ slot.pty_name }} {{ music(slot) }}</span>
            <span class="ps" v-if="slot.ps_assembled">节目名 {{ slot.ps_assembled }}</span>
            <span class="ps" v-else-if="slot.segment_text">{{ slot.segment_text }}</span>
            <div class="freq" v-if="slot.af_plan && slot.af_plan.length">
              <i v-for="mhz in slot.af_plan" :key="mhz">{{ Number(mhz).toFixed(1) }}</i>
            </div>
            <span class="lamp-note" v-if="slot.af_label" :class="'lamp-text-' + (slot.af_lamp || 'off')">{{ slot.af_label }}</span>
          </article>
          <p v-if="!aired.length" class="empty">正式播出册还是空的</p>
        </div>
      </section>
      <section class="rail-block">
        <header class="rail-head"><h2>废组匣</h2></header>
        <div class="rail-scroll">
          <article v-for="ticket in scrap" :key="ticket.id" class="scrap-card">
            <strong>{{ ticket.reel_no || ('带轴 ' + ticket.reel_id) }}</strong>
            <span class="ps">{{ ticket.reason_text }}</span>
          </article>
          <p v-if="!scrap.length" class="empty">废组匣是空的</p>
        </div>
      </section>
    </aside>
  `,
};
