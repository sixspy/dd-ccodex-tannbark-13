const ViewPeripherals = {
  emits: ["msg"],
  data() {
    return { check: null };
  },
  async mounted() {
    await this.reload();
  },
  methods: {
    async reload() {
      try {
        this.check = await BarkApi.jointCheck();
      } catch (e) {
        this.$emit("msg", e.message);
      }
    },
  },
  template: `
  <div>
    <div class="panel">
      <h3>外设联合点检</h3>
      <p style="font-size:0.82rem;color:#c4a574">
        空桩不伪装在线；未回执正式计量与联锁故障一并列入点检结论。
      </p>
      <div class="row">
        <span class="tag" :class="check && check.live_ready?'ok':'bad'">
          在线就绪：{{ check && check.live_ready ? '是' : '否（空桩）' }}
        </span>
        <span class="tag" :class="check && check.unreceipted_formal?'bad':'ok'">
          未回执正式计量：{{ check ? check.unreceipted_formal : 0 }}
        </span>
        <span class="tag">正确性口径：{{ check ? check.correctness_path : '—' }}</span>
        <button class="btn btn-ghost" @click="reload">重新联检</button>
      </div>
    </div>
    <div class="panel" v-if="check">
      <h3>设备清单</h3>
      <table class="data">
        <thead><tr><th>设备</th><th>状态</th><th>实时读取</th><th>说明</th></tr></thead>
        <tbody>
          <tr v-for="d in check.items" :key="d.device">
            <td>{{ d.device }}</td><td>{{ d.meta.status }}</td>
            <td><span class="tag" :class="d.live.stub?'bad':'ok'">{{ d.live.stub?'空桩':'在线' }}</span> {{ d.live.error || '' }}</td>
            <td>{{ d.meta.note }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <div class="panel" v-if="check">
      <h3>联锁故障泵</h3>
      <p v-if="!check.interlock_faults.length" class="tag ok">无</p>
      <p v-else style="color:#b85c4a">{{ check.interlock_faults.join('、') }}</p>
    </div>
  </div>
  `,
};
