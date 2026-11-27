import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// The API URL comes from VITE_API_BASE_URL (.env); nothing is hard-coded here.
export default defineConfig({
    plugins: [react()],
    server: { port: 5173, strictPort: true },
})
