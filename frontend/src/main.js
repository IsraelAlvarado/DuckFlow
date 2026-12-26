import { mount } from 'svelte';
import './app.css';
// @ts-ignore
import Shell from './Shell.svelte';

const targetElement = document.getElementById('app');

if (!targetElement) {
  throw new Error("No se encontró el elemento raíz con el id 'app'");
}

const app = mount(Shell, {
  target: targetElement,
});

export default app;