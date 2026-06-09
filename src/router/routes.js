// src/router/routes.js
// Route-level code splitting: load pages on demand so the initial bundle stays small

const HomePage = () => import('src/pages/home/HomePage.vue')
const HistoryPage = () => import('src/pages/home/History.vue')
const SigsSearchPage = () => import('src/pages/Search/SigsSearchPage.vue')
const HigsSearchPage = () => import('src/pages/Search/HigsSearchPage.vue')
const MigsSearchPage = () => import('src/pages/Search/MigsSearchPage.vue')
const VigsSearchPage = () => import('src/pages/Search/VigsSearchPage.vue')
const OthersSearchPage = () => import('src/pages/Search/OthersSearchPage.vue')
const AboutPage = () => import('src/pages/About/AboutPage.vue')
const HelpPage = () => import('src/pages/Help/HelpPage.vue')
const BlastSearch = () => import('src/pages/Tools/BlastSearch.vue')
const MigsDetail = () => import('src/pages/Search/MigsDetail.vue')
const VigsDetail = () => import('src/pages/Search/VigsDetail.vue')
const HigsDetail = () => import('src/pages/Search/HigsDetail.vue')
const SigsDetail = () => import('src/pages/Search/SigsDetail.vue')
const OthersDetail = () => import('src/pages/Search/OthersDetail.vue')
const DocumentExtractionPage = () => import('src/pages/Tools/DocumentExtractionPage.vue')
const AssistantPage = () => import('src/pages/Tools/AssistantPage.vue')
const DownloadPage = () => import('src/pages/download/DownloadPage.vue')
const PerfAuditPage = () => import('src/pages/Tools/PerfAuditPage.vue')

const routes = [
  {
    path: '/',
    component: () => import('../layouts/MainLayout.vue'),
    children: [
      {
        path: '/',
        component: HomePage,
        meta: {
          title: 'Home',
          showMenu: true,
        },
      },
      {
        path: 'history',
        name: 'history',
        component: HistoryPage,
        meta: {
          title: 'History',
          showMenu: true,
        },
      },

      // SIGS page
      {
        path: 'sigs',
        name: 'sigs',
        component: SigsSearchPage,
        meta: {
          title: 'SIGS',
          showMenu: true,
        },
      },
      {
        path: 'sigs/:key',
        name: 'sigs-detail',
        component: SigsDetail,
        meta: { title: 'SIGS Detail', showMenu: false },
      },

      // HIGS page
      {
        path: 'higs',
        name: 'higs',
        component: HigsSearchPage,
        meta: {
          title: 'HIGS',
          showMenu: true,
        },
      },
      {
        path: 'higs/:key',
        name: 'higs-detail',
        component: HigsDetail,
        meta: { title: 'HIGS Detail', showMenu: false },
      },

      // MIGS page
      {
        path: 'migs',
        name: 'migs',
        component: MigsSearchPage,
        meta: {
          title: 'MIGS',
          showMenu: true,
        },
      },
      {
        path: 'migs/:key',
        name: 'migs-detail',
        component: MigsDetail,
        meta: { title: 'MIGS Detail', showMenu: false },
      },

      // VIGS page
      {
        path: 'vigs',
        name: 'vigs',
        component: VigsSearchPage,
        meta: {
          title: 'VIGS',
          showMenu: true,
        },
      },
      {
        path: 'vigs/:key',
        name: 'vigs-detail',
        component: VigsDetail,
        meta: { title: 'VIGS Detail', showMenu: false },
      },

      // OTHERS page
      {
        path: 'others',
        name: 'others',
        component: OthersSearchPage,
        meta: {
          title: 'Others',
          showMenu: true,
        },
      },
      {
        path: 'others/:key',
        name: 'others-detail',
        component: OthersDetail,
        meta: { title: 'Others Detail', showMenu: false },
      },

      // About page
      {
        path: 'about',
        name: 'about',
        component: AboutPage,
        meta: {
          title: 'About',
          showMenu: true,
        },
      },

      // Help page
      {
        path: 'help',
        name: 'help',
        component: HelpPage,
        meta: {
          title: 'Help',
          showMenu: true,
        },
      },

      // BLAST function
      {
        path: 'blast',
        name: 'blast',
        component: BlastSearch,
        meta: {
          title: 'Blast',
          showMenu: true,
        },
      },
      // AI_article_search page
      {
        path: 'AI_article_search',
        name: 'AI_article_search',
        component: DocumentExtractionPage,
        meta: {
          title: 'AI_article_search',
          showMenu: true,
        },
      },
      {
        path: 'reference-extraction',
        redirect: '/AI_article_search',
        meta: {
          title: 'AI_article_search',
          showMenu: false,
        },
      },
      // Assistant page
      {
        path: 'assistant',
        name: 'assistant',
        component: AssistantPage,
        meta: {
          title: 'AI Assistant',
          showMenu: true,
        },
      },
      // Download page
      {
        path: 'download',
        name: 'download',
        component: DownloadPage,
        meta: {
          title: 'Download',
          showMenu: true,
        },
      },
      {
        path: 'perf-audit',
        name: 'perf-audit',
        component: PerfAuditPage,
        meta: {
          title: 'Perf Audit',
          showMenu: true,
        },
      },
    ],
  },

  // Catch-all 404
  {
    path: '/:catchAll(.*)*',
    name: 'not-found',
    component: () => import('../components/ErrorNotFound.vue'),
    meta: {
      title: 'Page Not Found',
      showMenu: false,
    },
  },
]

export default routes
