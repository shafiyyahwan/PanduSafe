
import { defineComponent, h } from 'vue'

const iconPaths = {
  car: [
    'M5 17h14l-1-8a2 2 0 0 0-2-2H8a2 2 0 0 0-2 2l-1 8Z',
    'M5 12h14',
    'M7 17v2',
    'M17 17v2',
    'M8 14h.01',
    'M16 14h.01',
  ],

  moon: [
    'M20.985 12.486A9 9 0 0 1 11.514 3.015a9 9 0 1 0 9.47 9.47Z',
  ],

  sun: [
    'M12 2v2',
    'M12 20v2',
    'M4.93 4.93l1.42 1.42',
    'M17.65 17.65l1.42 1.42',
    'M2 12h2',
    'M20 12h2',
    'M4.93 19.07l1.42-1.42',
    'M17.65 6.35l1.42-1.42',
    'M16 12a4 4 0 1 1-8 0 4 4 0 0 1 8 0Z',
  ],

  video: [
    'M14 10.5 19 7v10l-5-3.5',
    'M3 7a2 2 0 0 1 2-2h7a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z',
  ],

  play: ['m8 5 11 7-11 7V5Z'],

  bell: [
    'M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9',
    'M10 21h4',
  ],

  arrow: [
    'M5 12h14',
    'm13 6 6 6-6 6',
  ],

  eye: [
    'M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z',
    'M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z',
  ],

  mouth: [
    'M3 12c3-4 6-4 9 0 3-4 6-4 9 0-2 5-5 7-9 7s-7-2-9-7Z',
    'M3 12h18',
  ],

  head: [
    'M12 12a5 5 0 1 0 0-10 5 5 0 0 0 0 10Z',
    'M4 22v-3a8 8 0 0 1 16 0v3',
  ],

  volume: [
    'M11 5 6 9H3v6h3l5 4V5Z',
    'M15.5 8.5a5 5 0 0 1 0 7',
    'M18.5 5.5a9 9 0 0 1 0 13',
  ],

  pin: [
    'M20 10c0 5-8 12-8 12S4 15 4 10a8 8 0 1 1 16 0Z',
    'M12 13a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z',
  ],

  alert: [
    'M12 3 2 21h20L12 3Z',
    'M12 9v5',
    'M12 18h.01',
  ],

  // DASHBOARD
  home: [
    'M3 10.5 12 3l9 7.5',
    'M5 9.5V21h14V9.5',
    'M9 21v-7h6v7',
  ],

  // ALERT HISTORY
  history: [
    'M3 12a9 9 0 1 0 3-6.7',
    'M3 3v5h5',
    'M12 7v5l3 2',
  ],

  // EMERGENCY CONTACTS
  users: [
    'M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2',
    'M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8Z',
    'M22 21v-2a4 4 0 0 0-3-3.87',
    'M16 3.13a4 4 0 0 1 0 7.75',
  ],

  // SETTINGS
  settings: [
    'M12 15.5a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7Z',
    'M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06-1.91 1.91-.06-.06A1.65 1.65 0 0 0 16 18.4a1.65 1.65 0 0 0-1 1.5V20h-6v-.1a1.65 1.65 0 0 0-1-1.5 1.65 1.65 0 0 0-1.82.33l-.06.06-1.91-1.91.06-.06A1.65 1.65 0 0 0 4.6 15a1.65 1.65 0 0 0-1.5-1H3v-4h.1a1.65 1.65 0 0 0 1.5-1 1.65 1.65 0 0 0-.33-1.82l-.06-.06 1.91-1.91.06.06A1.65 1.65 0 0 0 8 5.6a1.65 1.65 0 0 0 1-1.5V4h6v.1a1.65 1.65 0 0 0 1 1.5 1.65 1.65 0 0 0 1.82-.33l.06-.06 1.91 1.91-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.5 1h.1v4h-.1a1.65 1.65 0 0 0-1.5 1Z',
  ],

  // SIDEBAR COLLAPSE
  'panel-left-close': [
    'M3 4h18v16H3z',
    'M9 4v16',
    'm16 9-3 3 3 3',
  ],

  'panel-left-open': [
    'M3 4h18v16H3z',
    'M9 4v16',
    'm14 9 3 3-3 3',
  ],
}

const SvgIcon = defineComponent({
  name: 'SvgIcon',

  props: {
    name: { type: String, required: true },
    size: { type: [Number, String], default: 20 },
  },

  setup(props, { attrs }) {
    return () =>
      h(
        'svg',
        {
          xmlns: 'http://www.w3.org/2000/svg',
          viewBox: '0 0 24 24',
          width: props.size,
          height: props.size,
          fill: 'none',
          stroke: 'currentColor',
          'stroke-width': 1.8,
          'stroke-linecap': 'round',
          'stroke-linejoin': 'round',
          'aria-hidden': 'true',
          ...attrs,
        },
        (iconPaths[props.name] || []).map((d) =>
          h('path', { d }),
        ),
      )
  },
})

export default SvgIcon
