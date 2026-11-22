// Точка входа фронта: монтирует корневой компонент в #app.
import { mount } from 'svelte';
import App from './App.svelte';

mount(App, { target: document.getElementById('app') });
