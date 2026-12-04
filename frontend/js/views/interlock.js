const ViewInterlock = {
  props: { canWrite: Boolean },
  emits: ["msg"],
  data() {
    return {
      pumps: [],
      batches: [],
      selected: null,
      state: null,
      form: { pump_code: "", batch_id: null, note: "" },
      resetForm: { receipt_code: "", memo: "" },
      meterForm: { attempt_no: "", liters: 10, note: "" },
    };
  },
  async mounted() {
    await this.reload();
  },
  methods: {
    async reload() {
      try {
        const [p, b] = await Promise.all([BarkApi.pumps(), BarkApi.batches()]);
        this.pumps = p.items || [];
        this.batches = b.items || [];
        if (!this.selected && this.pumps.length) await this.select(this.pumps[0].id);
        else if (this.selected) await this.select(this.selected.pump.id);
      } catch (e) {
        this.$emit("msg", e.message);
      }
    },
    async select(id) {
      try {
        const r = await BarkApi.pumpDetail(id);
        this.selected = r;
        this.state = r.pump;
      } catch (e) {
        this.$emit("msg", e.message);
      }
    },
    async createPump() {
      try {
        await BarkApi.pumpCreate({
          ...this.form,
          batch_id: this.form.batch_id ? Number(this.form.batch_id) : null,
        });
        this.$emit("msg", "加脂泵已登记（初始未复位）");
        await this.reload();
      } catch (e) {
        this.$emit("msg", e.message);
      }
    },
    async doReset() {
      if (!this.selected) return;
      try {
        await BarkApi.pumpReset(this.selected.pump.id, {
          receipt_code: this.resetForm.receipt_code,
          memo: this.resetForm.memo,
        });
        this.$emit("msg", "联锁已复位，回执已落库");
        await this.reload();
      } catch (e) {
        this.$emit("msg", e.message);
      }
    },
    async doTrip() {
      if (!this.selected) return;
      try {
        await BarkApi.pumpTrip(this.selected.pump.id, { reason: "联锁点检断开" });
        this.$emit("msg", "联锁已断开，泵态回未复位");
        await this.reload();
      } catch (e) {
        this.$emit("msg", e.message);
      }
    },
    async doMeter() {
      if (!this.selected) return;
      try {
        const r = await BarkApi.pumpMeter(this.selected.pump.id, {
          attempt_no: this.meterForm.attempt_no,
          liters: Number(this.meterForm.liters),
          note: this.meterForm.note,
        });
        this.$emit(
          "msg",
          r.item.stage === "formal"
            ? "复位核验通过：已同事务落正式栏"
            : "复位回执未落：只入影子匣，正式栏零新增"
        );
        await this.reload();
      } catch (e) {
        this.$emit("msg", e.message);
      }
    },
  },
  template: `
  <div>
    <div class="panel">
      <h3>加脂泵联锁</h3>
      <p style="font-size:0.82rem;color:#c4a574">
        甲路径口径：联锁复位核验与正式计量写入同事务；复位回执未落，计量只入影子匣，正式栏零新增。影子匣不得升正。
      </p>
      <table class="data">
        <thead><tr><th>泵号</th><th>场次</th><th>联锁</th><th>在案回执</th><th>未回执正式</th><th>判词</th><th></th></tr></thead>
        <tbody>
          <tr v-for="p in pumps" :key="p.id">
            <td>{{ p.pump_code }}</td><td>{{ p.batch_code || '—' }}</td>
            <td><span class="tag" :class="p.interlock_state==='已复位'?'ok':'bad'">{{ p.interlock_state }}</span></td>
            <td>{{ p.latest_reset ? p.latest_reset.receipt_code : '—' }}</td>
            <td><span class="tag" :class="p.unreceipted_formal?'bad':'ok'">{{ p.unreceipted_formal }}</span></td>
            <td><span class="tag" :class="p.can_meter?'ok':'bad'">{{ p.can_meter?'可计':'禁计' }}</span> {{ p.meter_verdict }}</td>
            <td><button class="btn btn-ghost" @click="select(p.id)">核此泵</button></td>
          </tr>
        </tbody>
      </table>
    </div>
    <div class="panel" v-if="canWrite">
      <h3>登记加脂泵</h3>
      <div class="row">
        <label>泵号<input v-model="form.pump_code"/></label>
        <label>鞣场次<select v-model="form.batch_id"><option :value="null">可选</option>
          <option v-for="b in batches" :key="b.id" :value="b.id">{{ b.batch_code }}</option></select></label>
        <label>备注<input v-model="form.note"/></label>
        <button class="btn" @click="createPump">登记</button>
      </div>
    </div>
    <div class="panel" v-if="canWrite && selected">
      <h3>联锁复位 / 断开 · {{ selected.pump.pump_code }}</h3>
      <div class="row">
        <label>复位回执号<input v-model="resetForm.receipt_code"/></label>
        <label>复核备注<input v-model="resetForm.memo"/></label>
        <button class="btn" @click="doReset">复位并落回执</button>
        <button class="btn btn-ghost" @click="doTrip">断开联锁</button>
      </div>
      <p style="font-size:0.78rem;color:#8a9468;margin-top:8px">
        回执是正式计量的唯一凭据；断开联锁会在案未核销回执一并作废。
      </p>
    </div>
    <div class="panel" v-if="canWrite && selected">
      <h3>计量落账 · {{ selected.pump.pump_code }}</h3>
      <p style="font-size:0.82rem;color:#c4a574">
        当前：{{ selected.pump.can_meter ? '可计（正式栏）' : '禁计（只入影子匣）' }}
      </p>
      <div class="row">
        <label>计量单号<input v-model="meterForm.attempt_no"/></label>
        <label>升数<input type="number" step="0.1" v-model.number="meterForm.liters"/></label>
        <label>备注<input v-model="meterForm.note"/></label>
        <button class="btn" @click="doMeter">提交计量</button>
      </div>
    </div>
    <div class="panel" v-if="selected">
      <h3>正式栏 / 影子匣</h3>
      <table class="data">
        <thead><tr><th>栏位</th><th>单号</th><th>升数</th><th>复位回执</th><th>备注</th></tr></thead>
        <tbody>
          <tr v-for="m in selected.formal" :key="'f'+m.id">
            <td><span class="tag ok">正式</span></td><td>{{ m.attempt_no }}</td><td>{{ m.liters }}</td>
            <td>{{ m.reset_receipt_code || '—未回执' }}</td><td>{{ m.note }}</td>
          </tr>
          <tr v-for="m in selected.shadow" :key="'s'+m.id">
            <td><span class="tag bad">影子</span></td><td>{{ m.attempt_no }}</td><td>{{ m.liters }}</td>
            <td>{{ m.reason }}</td><td>{{ m.note }}</td>
          </tr>
        </tbody>
      </table>
      <p style="font-size:0.78rem;color:#8a9468">影子匣只暂存，不得升正；复位回执落库后重计量方进正式栏。</p>
    </div>
  </div>
  `,
};
