// src/router/routes.js

import HomePage from 'src/pages/home/HomePage.vue'
import SigsSearchPage from 'src/pages/Search/SigsSearchPage.vue'
import HigsSearchPage from 'src/pages/Search/HigsSearchPage.vue'
import MigsSearchPage from 'src/pages/Search/MigsSearchPage.vue'
import VigsSearchPage from 'src/pages/Search/VigsSearchPage.vue'
import OthersSearchPage from 'src/pages/Search/OthersSearchPage.vue'
import AboutPage from 'src/pages/About/AboutPage.vue'
import HelpPage from 'src/pages/Help/HelpPage.vue'
import BlastSearch from 'src/pages/Tools/BlastSearch.vue'
import MigsDetail from 'src/pages/Search/MigsDetail.vue'
import VigsDetail from 'src/pages/Search/VigsDetail.vue'
import HigsDetail from 'src/pages/Search/HigsDetail.vue'
import SigsDetail from 'src/pages/Search/SigsDetail.vue'
import OthersDetail from 'src/pages/Search/OthersDetail.vue'
import DocumentExtractionPage from 'src/pages/Tools/DocumentExtractionPage.vue'
import AssistantPage from 'src/pages/Tools/AssistantPage.vue'
import DownloadPage from 'src/pages/download/DownloadPage.vue'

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

      //VIGS Page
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

      // Potential Target Genes page
      {
        path: 'potential-target-genes',
        name: 'potential-target-genes',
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

      // Potential Target Genes page
      {
        path: 'about',
        name: 'about',
        component: AboutPage,
        meta: {
          title: 'About',
          showMenu: true,
        },
      },

      // Potential Target Genes page
      {
        path: 'help',
        name: 'help',
        component: HelpPage,
        meta: {
          title: 'Help',
          showMenu: true,
        },
      },


      // Blast fuction
      {
        path: 'blast',
        name: 'blast',
        component: BlastSearch,
        meta: {
          title: 'Blast',
          showMenu: true,
        },
      },
      // Document Extraction page
      {
        path: 'document',
        name: 'document-extraction',
        component: DocumentExtractionPage,
        meta: {
          title: 'Document Extraction',
          showMenu: true,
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