const ViewDashboard = {
  emits: ["msg"],
  data() {
    return { stats: {}, meta: null };
  },
  async mounted() {
    await this.reload();
  },
  methods: {
    async reload() {
      try {
        const [d, m] = await Promise.all([BarkApi.dashboard(), BarkApi.meta()]);
        this.stats = d.data || {};
        this.meta = m;
      } catch (e) {
        this.$emit("msg", e.message);
      }
    },
  },
  template: `
  <div>
    <div class="flow-chain">
      <span>加脂泵联锁</span><span class="sep">→</span>
      <span>加脂计量</span><span class="sep">→</span>
      <span>生皮入池</span><span class="sep">→</span>
      <span>浸酸测值</span><span class="sep">→</span>
      <span>鞣液封存</span><span class="sep">→</span>
      <span>鞣制结批</span><span class="sep">→</span>
      <span>厚度检选</span><span class="sep">→</span>
      <span>成革库位</span><span class="sep">→</span>
      <span>裁样发运</span>
    </div>
    <div class="panel">
      <h3>本班收束 · 加脂泵联锁</h3>
      <div class="stat-grid">
        <div class="stat-card"><div class="num">{{ stats.fat_pumps || 0 }}</div><div class="lbl">加脂泵</div></div>
        <div class="stat-card"><div class="num">{{ stats.fat_pump_faults || 0 }}</div><div class="lbl">联锁/回执故障</div></div>
        <div class="stat-card"><div class="num">{{ stats.fat_formal || 0 }}</div><div class="lbl">正式计量</div></div>
        <div class="stat-card"><div class="num">{{ stats.fat_shadow || 0 }}</div><div class="lbl">影子匣</div></div>
        <div class="stat-card"><div class="num">{{ stats.fat_unreceipted || 0 }}</div><div class="lbl">未回执正式（应止于夹具）</div></div>
      </div>
      <p style="font-size:0.8rem;color:#c4a574;margin-top:10px">
        主链路：加脂泵联锁未复位禁计量落账 · 正确性口径：甲（复位核验与正式写入同事务，失败正式栏零新增）
      </p>
    </div>
    <div class="panel">
      <h3>台账概览</h3>
      <div class="stat-grid">
        <div class="stat-card"><div class="num">{{ stats.hide_lots || 0 }}</div><div class="lbl">生皮批次</div></div>
        <div class="stat-card"><div class="num">{{ stats.pools || 0 }}</div><div class="lbl">入池单</div></div>
        <div class="stat-card"><div class="num">{{ stats.sealed_recipes || 0 }}</div><div class="lbl">已封存配方</div></div>
        <div class="stat-card"><div class="num">{{ stats.formal_batches || 0 }}</div><div class="lbl">正式结批</div></div>
        <div class="stat-card"><div class="num">{{ stats.passed_gauge || 0 }}</div><div class="lbl">合格检厚</div></div>
        <div class="stat-card"><div class="num">{{ stats.cut_orders || 0 }}</div><div class="lbl">发运单</div></div>
      </div>
      <button class="btn" style="margin-top:12px" @click="reload">刷新</button>
    </div>
    <div class="panel" v-if="meta">
      <h3>系统元信息</h3>
      <p style="font-size:0.88rem;line-height:1.7;color:#e8dcc8">
        {{ meta.name }} · {{ meta.domain }} / {{ meta.subdomain }}<br/>
        端口 {{ meta.port }} · 不变量：{{ (meta.invariants||[]).join('；') }}
      </p>
    </div>
  </div>
  `,
};