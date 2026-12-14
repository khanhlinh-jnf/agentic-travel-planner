import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './styles/fonts.css'
import { App } from './App'
import './styles/tokens.css'
import './styles/app.css'
import './styles/refinements.css'
import './styles/tracker.css'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
