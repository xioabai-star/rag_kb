<script setup>
defineProps({ name: { type: String, required: true } })

const paths = {
  plus: 'M12 5v14M5 12h14',
  chat: 'M20 11.5a7.5 7.5 0 0 1-7.5 7.5H5l-3 3V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2Z',
  file: 'M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8ZM14 2v6h6M8 13h8M8 17h6',
  book: 'M12 5c-3-2-6-2-10-1v15c4-1 7-1 10 1 3-2 6-2 10-1V4c-4-1-7-1-10 1ZM12 5v15',
  upload: 'M12 16V3M7 8l5-5 5 5M4 15v5a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-5',
  arrowUp: 'M12 20V4M5 11l7-7 7 7',
  arrowDown: 'M12 4v16M5 13l7 7 7-7',
  arrowRight: 'M4 12h16M13 5l7 7-7 7',
  chevron: 'm6 9 6 6 6-6',
  menu: 'M4 6h16M4 12h16M4 18h16',
  close: 'm6 6 12 12M6 18 18 6',
  logout: 'M9 4H5a1 1 0 0 0-1 1v14a1 1 0 0 0 1 1h4M14 8l4 4-4 4M9 12h12',
  copy: 'M9 9h11v12H9ZM15 9V3H3v12h6',
  check: 'm5 12 4 4L19 6',
  trash: 'M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7M14 10v7',
  retry: 'M20 7v5h-5M20 12a8 8 0 1 0-2 6',
  search: 'M10 18a8 8 0 1 0 0-16 8 8 0 0 0 0 16ZM16 16l6 6',
  receipt: 'M5 3l3 2 4-2 4 2 3-2v18l-3-2-4 2-4-2-3 2ZM9 9h6M9 13h6',
  cloud: 'M6 18a5 5 0 0 1 0-10 6 6 0 0 1 11-2 6 6 0 0 1 1 12ZM4 3v2M1 7h2',
}
</script>

<template>
  <svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">
    <path :d="paths[name] || paths.file" />
  </svg>
</template>
