<template>
  <ul class="cards">
    <li
      v-for="(card, index) in cards"
      :key="index"
      :class="getCardClass(index)"
      @click="switchCard(index)"
    >
      <h2>{{ card.title }}</h2>
      <p>{{ card.content }}</p>
    </li>
  </ul>
</template>

<script>
export default {
  name: 'CardSwitch',
  data() {
    return {
      currentIndex: 0,
      cards: [
        {
          title: 'SIGS',
          content: 'a non-transgenic RNA pesticide technology that delivers double-stranded RNA (dsRNA) directly to target pests via foliar sprays'
        },
        {
          title: 'MIGS',
          content: 'Microbe-Induced Gene Silencing employs beneficial microorganisms (e.g., bacteria, fungi) as "biological factories" to produce and deliver dsRNA to pests..'
        },
        {
          title: 'VIGS',
          content: 'Virus-Induced Gene Silencing uses modified, non-pathogenic viruses as vectors to deliver dsRNA into host plants..'
        },
        {
          title: 'HIGS',
          content: 'Host-Induced Gene Silencing leverages transgenic or gene-edited crops to produce pest-targeting dsRNA. .'
        }
      ]
    }
  },
  methods: {
    getCardClass(index) {
      const classes = ['card'];

      if (index === this.currentIndex) {
        classes.push('card--current');
      } else if (index === (this.currentIndex + 1) % this.cards.length) {
        classes.push('card--next');
      }

      return classes.join(' ');
    },
    switchCard(index) {
      if (index !== this.currentIndex) {
        this.currentIndex = index;
      }
    }
  },
  mounted() {
    // 添加卡片动画类
    this.$nextTick(() => {
      const cardsElement = this.$el;
      cardsElement.classList.add('cards--active');
    });
  }
}
</script>

<style scoped>
.cards {
  position: relative;
  list-style-type: none;
  padding: 0;
  max-width: 34em;
  margin: 30px auto;
}

.card {
  position: absolute;
  top: 0;
  left: 0;
  z-index: 2;
  background: #ccc;
  border-radius: 30px;
  padding: 50px; /* 保持50px内边距 */
  box-shadow: 0 0 40px #000;
  transform: translateY(0) rotate(4deg) translateX(25px) scale(1);
  transform-origin: 0 0;
  transition: transform 0.6s cubic-bezier(0.8, 0.2, 0.1, 0.8) 0.1s, background 0.4s linear;
  cursor: pointer;
  user-select: none;
  text-align: center; /* 添加居中对齐 */
}

.card :last-child {
  margin-bottom: 0;
}

.card--next {
  z-index: 5;
  transform: translateY(-25px) rotate(4deg) translateX(25px) scale(1);
}

.card--out {
  animation: card-out 0.6s cubic-bezier(0.8, 0.2, 0.1, 0.8);
  transform: translateY(-50px) rotate(8deg) translateX(55px) scale(0.95);
  z-index: 1;
  background: #bbb;
}

@keyframes card-out {
  0% {
    z-index: 20;
    transform: translateY(0px) rotate(-4deg);
  }
  50% {
    transform: translateY(-120%) rotate(-5deg) translateX(-40px);
  }
  80% {
    z-index: 1;
  }
  100% {
    transform: translateY(-50px) rotate(8deg) translateX(55px) scale(0.95);
  }
}

.card--current {
  cursor: auto;
  user-select: auto;
  position: relative;
  z-index: 10;
  opacity: 1;
  background: #EEE;
  transform: rotate(-1deg) translateX(0%) scale(1);
}

h2 { /* 缩小标题字体大小 */
  text-align: center; /* 标题居中 */
}

/* 移除body样式，避免影响全局样式 */
</style>
