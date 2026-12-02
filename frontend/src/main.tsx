import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import App from './App'
import { WatchConfirmation } from './components/WatchConfirmation'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <WatchConfirmation><App /></WatchConfirmation>
  </StrictMode>,
)
