window.ReelLane = {
  props: {
    reels: { type: Array, default: () => [] },
    selectedId: { type: Number, default: 0 },
  },
  emits: ["pick"],
  methods: {
    label(verdict) {
      if (verdict === "aired") return "在播";
      if (verdict === "scrapped") return "废组";
      return "未定";
    },
    clock(text) {
      if (!text) return "";
      return String(text).replace("T", " ").replace("+00:00", "");
    },
  },
  template: `
    <aside class="lane">
      <header class="lane-head">
        <p class="eyebrow">带轴</p>
        <h2>入台时间线</h2>
      </header>
      <div class="lane-scroll">
        <button
          v-for="row in reels"
          :key="row.id"
          class="reel-card"
          :class="{ on: row.id === selectedId, bad: row.verdict !== 'aired', good: row.verdict === 'aired' }"
          @click="$emit('pick', row)"
        >
          <span class="tick">{{ clock(row.received_at) }}</span>
          <strong>{{ row.reel_no }}</strong>
          <em class="chip" :class="row.verdict === 'aired' ? 'good' : 'bad'">{{ label(row.verdict) }}</em>
          <span class="meta">{{ row.pi_hex || '----' }} · {{ row.group_label || '未解' }} · {{ row.badge }}</span>
          <span class="ps">{{ row.ps_text || row.note || '没有备注' }}</span>
        </button>
        <p v-if="!reels.length" class="empty">这班还没有带轴</p>
      </div>
    </aside>
  `,
};
