import { createRouter, createWebHistory } from 'vue-router'
import { useSessionStore } from './stores/session'
import ChatView from './views/ChatView.vue'

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', component: ChatView, meta: { title: 'Fragen' } },
    {
      path: '/lernmodus',
      component: () => import('./views/QuizView.vue'),
      meta: { title: 'Lernmodus' },
    },
    {
      path: '/dokumente',
      component: () => import('./views/DocumentsView.vue'),
      meta: { title: 'Dokumente' },
      beforeEnter: async () => {
        const store = useSessionStore()
        await store.ensureLoaded()
        return store.session.is_admin || '/'
      },
    },
    { path: '/:pfad(.*)*', redirect: '/' },
  ],
  scrollBehavior: (to, _from, saved) => (to.path === '/' ? false : (saved ?? { top: 0 })),
})

router.afterEach((to) => {
  document.title = `${to.meta.title} | FIAE-Tutor`
})
