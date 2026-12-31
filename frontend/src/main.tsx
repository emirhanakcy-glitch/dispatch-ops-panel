import { createRoot } from 'react-dom/client'
import App from './App'
import './index.css'

// Not: React.StrictMode bilerek kullanılmıyor; geri tuşu (history) yönetimi çift efekt çalıştırmayı sevmez.
createRoot(document.getElementById('root')!).render(<App />)
