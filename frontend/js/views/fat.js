const ViewFat = {
  props: { canWrite: Boolean },
  emits: ["msg"],
  data() {
    return {
      pumps: [],
      batchId: null,
      form: { pump_code: "", batch_id: null, note: "" },
      meterForm: { pump_id: null, attempt_no: "", liters: 10, note: "" },
    };
  },
  async mounted() {
    await this.reload();
  },
  methods: {
    async reload() {
      try {
        const r = await BarkApi.pumps();
        this.pumps = r.items || [];
        if (!this.meterForm.pump_id && this.pumps.length) {
          this.meterForm.pump_id = this.pumps[0].id;
        }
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
        this.$emit("msg", "加脂泵已登记");
        await this.reload();
      } catch (e) {
        this.$emit("msg", e.message);
      }
    },
    async doMeter() {
      try {
        const pid = Number(this.meterForm.pump_id);
        const r = await BarkApi.pumpMeter(pid, {
          attempt_no: this.meterForm.attempt_no,
          liters: Number(this.meterForm.liters),
          note: this.meterForm.note,
        });
        this.$emit(
          "msg",
          r.item.stage === "formal"
            ? "已落正式栏"
            : "禁计：只入影子匣，正式栏零新增"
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
      <h3>加脂计量（甲口径）</h3>
      <p style="font-size:0.82rem;color:#c4a574">
        联锁未复位 / 复位回执未落时，计量只入影子匣；正式栏零新增。影子匣不得升正。
      </p>
      <table class="data">
        <thead><tr><th>泵号</th><th>场次</th><th>联锁</th><th>回执</th><th>栏位判词</th></tr></thead>
        <tbody>
          <tr v-for="p in pumps" :key="p.id">
            <td>{{ p.pump_code }}</td><td>{{ p.batch_code || '—' }}</td>
            <td><span class="tag" :class="p.interlock_state==='已复位'?'ok':'bad'">{{ p.interlock_state }}</span></td>
            <td>{{ p.latest_reset ? p.latest_reset.receipt_code : '未落' }}</td>
            <td>
              <span class="tag" :class="p.can_meter?'ok':'bad'">{{ p.can_meter?'可计':'禁计' }}</span>
              {{ p.meter_verdict }}
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <div class="panel" v-if="canWrite">
      <h3>提交计量</h3>
      <div class="row">
        <label>泵<select v-model="meterForm.pump_id"><option :value="null">选择</option>
          <option v-for="p in pumps" :key="p.id" :value="p.id">{{ p.pump_code }}（{{ p.can_meter?'可计':'禁计' }}）</option></select></label>
        <label>计量单号<input v-model="meterForm.attempt_no"/></label>
        <label>升数<input type="number" step="0.1" v-model.number="meterForm.liters"/></label>
        <label>备注<input v-model="meterForm.note"/></label>
        <button class="btn" @click="doMeter">提交</button>
      </div>
      <p style="font-size:0.78rem;color:#8a9468">
        联锁页起手核复位回执，再到本页计量；复位回执未落，计量只许进影子匣。
      </p>
    </div>
    <div class="panel" v-if="canWrite">
      <h3>补登记加脂泵</h3>
      <div class="row">
        <label>泵号<input v-model="form.pump_code"/></label>
        <label>场次号<input v-model.number="form.batch_id"/></label>
        <label>备注<input v-model="form.note"/></label>
        <button class="btn btn-ghost" @click="createPump">登记</button>
      </div>
    </div>
  </div>
  `,
};
