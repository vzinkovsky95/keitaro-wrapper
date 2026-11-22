// Сборка фронта: Svelte через vite. Результат — frontend/dist, его раздаёт FastAPI.
import { defineConfig } from 'vite';
import { svelte } from '@sveltejs/vite-plugin-svelte';

export default defineConfig({
  plugins: [svelte()],
});
