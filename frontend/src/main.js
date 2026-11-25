// Точка входа фронта: подключает общие стили и монтирует корневой компонент в #app.
import { mount } from 'svelte';
import './styles.css';
import App from './App.svelte';

mount(App, { target: document.getElementById('app') });
