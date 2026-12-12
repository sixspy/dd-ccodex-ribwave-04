window.BlockDeck = {
  props: {
    form: { type: Object, required: true },
    preview: { type: Object, default: null },
    busy: { type: Boolean, default: false },
    heading: { type: String, default: "分组预览" },
    showPush: { type: Boolean, default: true },
    showDecode: { type: Boolean, default: true },
    showBlocks: { type: Boolean, default: true },
  },
  emits: ["decode", "push"],
  computed: {
    blocks() {
      return (this.preview && this.preview.blocks) || [];
    },
    afText() {
      const rows = (this.preview && this.preview.af) || [];
      if (!rows.length) return "这组没有交替频率";
      return rows.map((item) => item.label).join("  ");
    },
    afLamp() {
      const lamp = (this.preview && this.preview.af_lamp) || "off";
      return { lamp, text: ((this.preview && this.preview.af_state) || {}).label || "" };
    },
  },
  methods: {
    bitHint(block) {
      if (!block || block.ok) return "校验对齐";
      if (block.clash) return "偏移落到另一组型";
      if (block.error_bit === null || block.error_bit === undefined) return "校验对不上";
      return "高位起第 " + (block.error_bit + 1) + " 位";
    },
  },
  template: `
    <section class="deck">
      <header class="deck-head">
        <p class="eyebrow">RDS</p>
        <h2>{{ heading }}</h2>
      </header>
      <div class="composer">
        <label>带号</label>
        <input v-model="form.reel_no" maxlength="40" />
        <label>分组十六进制</label>
        <textarea v-model="form.hex_body" spellcheck="false" placeholder="四块信息字，或带校验字的 28 位"></textarea>
        <label>备注</label>
        <input v-model="form.note" maxlength="200" />
        <div class="row">
          <button v-if="showDecode" class="ghost" type="button" :disabled="busy" @click="$emit('decode')">先预览</button>
          <button v-if="showPush" class="primary" type="button" :disabled="busy" @click="$emit('push')">送入播出</button>
        </div>
      </div>
      <div class="summary" v-if="preview">
        <div>
          <b>{{ preview.group_code || '未解出' }}</b>
          <span v-if="preview.pi_hex"> · {{ preview.pi_hex }} {{ preview.call_name }}</span>
          <span v-if="preview.pty_name"> · {{ preview.pty_name }}</span>
        </div>
        <div class="sub">
          {{ preview.crc_label || '还没有校验' }}
          <span v-if="preview.ps_pair"> · 节目名段 {{ preview.ps_pair }}</span>
          <span v-if="preview.clock && preview.clock.iso"> · {{ preview.clock.iso }}</span>
          <span v-if="preview.radiotext && preview.radiotext.text"> · 文本 {{ preview.radiotext.text }}</span>
        </div>
        <div class="sub">{{ afText }}</div>
        <div class="cover-lamp" :class="'lamp-' + afLamp.lamp" v-if="preview.af_carries">
          <span class="lamp-dot"></span>
          <span class="lamp-text">{{ afLamp.text || '完整覆盖灯无表' }}</span>
        </div>
        <div class="cover-lamp lamp-off" v-else-if="preview.parsed">
          <span class="lamp-dot"></span>
          <span class="lamp-text">本组不带交替频率表，覆盖灯不亮</span>
        </div>
        <ul class="reasons" v-if="preview.reasons && preview.reasons.length">
          <li v-for="(reason, index) in preview.reasons" :key="index">{{ reason.text }}</li>
        </ul>
      </div>
      <div class="blocks" v-if="showBlocks">
        <article v-for="block in blocks" :key="block.name" class="block" :class="block.ok ? 'ok' : 'bad'">
          <div class="name">块 {{ block.name }}</div>
          <div class="hex">{{ block.info_hex }}</div>
          <div class="tiny">校验 {{ block.check_hex }}</div>
          <div class="tiny">综合征 {{ block.syndrome_hex }} / 预期 {{ block.expected_hex }}</div>
          <div class="tiny">{{ bitHint(block) }}</div>
        </article>
      </div>
    </section>
  `,
};
