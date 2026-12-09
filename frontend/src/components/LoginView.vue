<script setup>
import { ref } from 'vue'
import { login, register } from '../auth'
import AppIcon from './AppIcon.vue'

const emit = defineEmits(['authed'])
const mode = ref('login')
const username = ref('')
const password = ref('')
const showPassword = ref(false)
const errorMsg = ref('')
const loading = ref(false)

const switchMode = () => {
  mode.value = mode.value === 'login' ? 'register' : 'login'
  errorMsg.value = ''
  showPassword.value = false
}
const submit = async () => {
  if (loading.value) return
  if (!username.value.trim() || !password.value) {
    errorMsg.value = '请输入用户名和密码。'
    return
  }
  errorMsg.value = ''
  loading.value = true
  try {
    if (mode.value === 'register') await register(username.value.trim(), password.value)
    emit('authed', await login(username.value.trim(), password.value))
  } catch (e) {
    errorMsg.value = e.message || '暂时无法完成操作，请稍后重试。'
  } finally { loading.value = false }
}
</script>

<template>
  <div class="login-page">
    <header class="login-topbar"><div class="login-brand"><span class="brand-mark">知</span><span>企业知识库</span></div><span class="login-topbar-note">让知识服务每一天的工作</span></header>
    <main class="login-main">
      <section class="introduction" aria-label="产品介绍">
        <p class="intro-eyebrow">企业知识工作台</p>
        <h1>找到资料，<br />也找到答案。</h1>
        <p class="intro-description">把制度、流程与业务资料放在一起，<br />通过对话找到信息，沿着来源查看依据。</p>
        <div class="knowledge-preview" aria-hidden="true">
          <div class="preview-document"><span class="document-icon"><AppIcon name="file" /></span><div><strong>企业制度与流程</strong><p>让分散的资料成为可查的知识</p></div><AppIcon name="check" /></div>
          <div class="preview-connector"></div>
          <div class="preview-answer"><span class="preview-label"><AppIcon name="chat" />知识库助手</span><h2>从一个问题开始</h2><div class="preview-lines"><span></span><span></span><span></span></div><div class="preview-source"><AppIcon name="book" />回答附带引用来源<AppIcon name="arrowRight" /></div></div>
        </div>
        <div class="intro-features"><span><AppIcon name="check" />多轮对话</span><span><AppIcon name="check" />资料溯源</span><span><AppIcon name="check" />业务查询</span></div>
      </section>
      <section class="auth-section" :aria-label="mode === 'login' ? '登录' : '注册'">
        <div class="auth-form-wrap">
          <span class="auth-eyebrow">欢迎使用企业知识库</span>
          <h2>{{ mode === 'login' ? '登录你的工作台' : '创建你的账号' }}</h2>
          <p class="auth-description">{{ mode === 'login' ? '继续对话，找到工作需要的答案。' : '加入知识库，开启有来源的问答。' }}</p>
          <form class="auth-form" novalidate :aria-busy="loading" @submit.prevent="submit">
            <div class="field"><label for="auth-username">用户名</label><input id="auth-username" v-model="username" type="text" autocomplete="username" placeholder="请输入用户名" required :disabled="loading" :aria-invalid="!!errorMsg || undefined" :aria-describedby="errorMsg ? 'auth-error' : undefined" /></div>
            <div class="field"><label for="auth-password">密码</label><div class="password-field"><input id="auth-password" v-model="password" :type="showPassword ? 'text' : 'password'" :autocomplete="mode === 'login' ? 'current-password' : 'new-password'" placeholder="请输入密码" required :disabled="loading" :aria-invalid="!!errorMsg || undefined" :aria-describedby="errorMsg ? 'auth-error' : undefined" /><button type="button" class="password-toggle" :aria-pressed="showPassword" :disabled="loading" @click="showPassword = !showPassword">{{ showPassword ? '隐藏' : '显示' }}<span class="sr-only">密码</span></button></div></div>
            <p v-if="errorMsg" id="auth-error" class="auth-error" role="alert">{{ errorMsg }}</p>
            <button type="submit" class="primary-btn auth-submit" :disabled="loading">{{ loading ? '请稍候…' : mode === 'login' ? '登录工作台' : '注册并登录' }}<AppIcon v-if="!loading" name="arrowRight" /></button>
          </form>
          <p class="auth-switch">{{ mode === 'login' ? '还没有账号？' : '已有账号？' }}<button class="text-btn" :disabled="loading" @click="switchMode">{{ mode === 'login' ? '创建账号' : '返回登录' }}</button></p>
          <p class="demo-account">演示账号 <code>admin</code><span>/</span><code>admin123</code></p>
        </div>
      </section>
    </main>
    <footer class="login-footer"><span>企业知识库 · 让信息有迹可循</span><span>文档问答 / 业务查询 / 出行助手</span></footer>
  </div>
</template>

<style scoped>
.login-page { min-height: 100dvh; display: flex; flex-direction: column; background: var(--canvas); }
.login-topbar { display: flex; align-items: center; justify-content: space-between; padding: 27px 48px; }
.login-brand { display: flex; align-items: center; gap: 12px; font-size: 19px; font-weight: 600; letter-spacing: -.5px; }
.login-topbar-note { color: var(--muted); font-size: 12px; }
.login-main { flex: 1; width: min(1100px, calc(100% - 96px)); margin: 30px auto; display: grid; grid-template-columns: 1.1fr 1fr; align-items: center; gap: 100px; }
.introduction { padding: 15px 0 25px; }
.intro-eyebrow { color: var(--accent); font-size: 11px; letter-spacing: 2px; margin-bottom: 22px; }
h1 { font-size: clamp(36px, 4vw, 50px); line-height: 1.4; font-weight: 600; letter-spacing: -2px; text-wrap: balance; }
.intro-description { color: var(--muted); line-height: 2; margin-top: 22px; font-size: 13px; }
.knowledge-preview { position: relative; max-width: 400px; margin-top: 37px; }
.preview-document { display: flex; align-items: center; gap: 13px; width: calc(100% - 35px); padding: 16px; background: var(--sidebar); border: 1px solid var(--border); border-radius: 9px; }
.document-icon { display: flex; align-items: center; justify-content: center; width: 35px; height: 39px; border-radius: 6px; background: #e0e9dd; color: var(--accent); }
.preview-document strong { font-size: 12px; font-weight: 500; }.preview-document p { font-size: 10px; color: var(--muted); margin-top: 5px; }
.preview-document > .icon { margin-left: auto; color: var(--accent); width: 15px; height: 15px; }
.preview-connector { height: 23px; width: 1px; background: #c5d2c5; margin-left: 37px; }
.preview-answer { width: calc(100% - 35px); margin-left: 35px; border: 1px solid var(--border); background: var(--surface); border-radius: 10px; padding: 20px; box-shadow: var(--shadow); }
.preview-label { display: flex; align-items: center; gap: 6px; color: var(--accent); font-size: 10px; }.preview-label .icon { width: 13px; height: 13px; }
.preview-answer h2 { font-size: 14px; font-weight: 500; margin-top: 14px; }
.preview-lines { margin-top: 12px; display: grid; gap: 8px; }.preview-lines span { height: 5px; border-radius: 2px; background: #edf1ea; }.preview-lines span:nth-child(2) { width: 92%; }.preview-lines span:nth-child(3) { width: 70%; }
.preview-source { display: flex; align-items: center; gap: 7px; border-top: 1px solid var(--border); margin-top: 18px; padding-top: 12px; font-size: 10px; color: var(--muted); }.preview-source .icon { width: 12px; height: 12px; }.preview-source .icon:last-child { margin-left: auto; }
.intro-features { display: flex; flex-wrap: wrap; gap: 24px; margin-top: 29px; color: var(--muted); font-size: 11px; }.intro-features span { display: flex; align-items: center; gap: 5px; }.intro-features .icon { width: 12px; height: 12px; color: var(--accent); }
.auth-section { border-left: 1px solid var(--border); padding: 35px 0 35px 65px; }
.auth-form-wrap { max-width: 350px; margin-left: auto; }
.auth-eyebrow { font-size: 11px; color: var(--muted); }.auth-form-wrap > h2 { font-size: 27px; letter-spacing: -.7px; font-weight: 600; margin-top: 13px; line-height: 1.5; }
.auth-description { font-size: 12px; color: var(--muted); margin-top: 10px; line-height: 1.8; }
.auth-form { margin-top: 34px; }.field { margin-bottom: 21px; }.field label { display: block; font-size: 12px; font-weight: 500; margin-bottom: 9px; }
.field input { display: block; width: 100%; padding: 12px 13px; border-radius: 7px; border: 1px solid #d6dfd4; background: var(--surface); font-size: 13px; line-height: 1.5; transition: border-color .2s, box-shadow .2s; }
.field input:focus { border-color: var(--accent); box-shadow: 0 0 0 3px #28614c0b; }.field input::placeholder { color: #8a958b; }
.password-field { position: relative; }.password-field input { padding-right: 56px; }.password-toggle { position: absolute; right: 12px; top: 50%; transform: translateY(-50%); font-size: 11px; color: var(--muted); padding: 4px; }
.auth-submit { width: 100%; justify-content: space-between; min-height: 46px; margin-top: 5px; font-size: 13px; padding-inline: 17px; }
.auth-submit .icon { width: 17px; height: 17px; }
.auth-error { font-size: 12px; color: var(--danger); padding: 10px 12px; background: var(--danger-soft); line-height: 1.8; border-radius: 6px; margin-bottom: 16px; overflow-wrap: anywhere; }
.auth-switch { display: flex; justify-content: center; align-items: center; gap: 7px; margin-top: 22px; font-size: 12px; color: var(--muted); }
.demo-account { display: flex; justify-content: center; align-items: center; gap: 7px; border-top: 1px solid var(--border); margin-top: 30px; padding-top: 19px; font-size: 10px; color: var(--muted); }.demo-account code { font-family: Consolas, monospace; font-size: 10px; }
.login-footer { display: flex; justify-content: space-between; gap: 20px; padding: 25px 48px; color: var(--muted); font-size: 10px; }
@media (max-width: 1100px) { .login-main { gap: 45px; }.auth-section { padding-left: 40px; } }
@media (max-width: 760px) {
  .login-topbar { padding: 22px 24px; }.login-topbar-note { display: none; }
  .login-main { width: min(420px, calc(100% - 48px)); display: block; margin: auto; padding: 28px 0 40px; }.introduction { display: none; }
  .auth-section { padding: 0; border: 0; }.auth-form-wrap { max-width: none; margin: 0; }.auth-form-wrap > h2 { font-size: 27px; }
  .field input { font-size: 16px; }.password-toggle { padding: 8px; right: 5px; }
  .login-footer { padding: 20px 24px; justify-content: center; text-align: center; }.login-footer span:last-child { display: none; }
}
</style>
