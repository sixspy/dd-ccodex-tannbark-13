const ViewLogin = {
  props: { msg: String, modelValue: Object },
  emits: ["login", "update:modelValue"],
  computed: {
    form() { return this.modelValue || { username: "", password: "" }; },
  },
  methods: {
    setField(k, ev) {
      const next = Object.assign({}, this.form, { [k]: ev.target.value });
      this.$emit("update:modelValue", next);
    },
  },
  template: `
  <div class="login-box">
    <div class="brand">制革鞣制台<small>其它垂类 · 鞣液封存与成革检选发运</small></div>
    <div class="row" style="flex-direction:column;align-items:stretch;margin-top:16px">
      <label>账号<input :value="form.username" @input="setField('username', $event)"/></label>
      <label>密码<input type="password" :value="form.password" @input="setField('password', $event)"/></label>
      <button class="btn" @click="$emit('login')">登录</button>
    </div>
    <div class="msg">{{ msg }}</div>
    <p style="color:#8a9468;font-size:0.8rem;margin-top:12px">
      演示：tanner / bark-demo · viewer 只读<br/>
      本班主链路：加脂泵联锁未复位禁计量落账（甲路径）。
    </p>
  </div>
  `,
};
