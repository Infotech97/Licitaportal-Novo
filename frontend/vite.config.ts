import {defineConfig} from 'vite';
import tailwindcss from '@tailwindcss/vite';
export default defineConfig({plugins:[tailwindcss()],server:{proxy:{'/api':process.env.API_PROXY_TARGET || 'http://localhost:8004'}}});
