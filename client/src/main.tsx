import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
// The fonts are bundled, not fetched from a CDN: the table may be offline,
// and the screen should not call out to a third party.
import '@fontsource/inter/400.css'
import '@fontsource/inter/500.css'
import '@fontsource/inter/600.css'
import '@fontsource/inter/700.css'
import '@fontsource/literata/400.css'
import './index.css'
import App from './App.tsx'
import { GameMasterView } from './gm/GameMasterView.tsx'
import { StringsContext, dictionary, tableLanguage } from './language/strings.ts'

// The language comes first: nothing is rendered before the table knows it.
const language = await tableLanguage()
document.documentElement.lang = language

// One client, two views: the table's at `/`, the game master's at `/gm`
// (ADR-0006). The backend serves the same page for both.
const gameMaster = window.location.pathname.replace(/\/+$/, '') === '/gm'
if (gameMaster) document.title = `${dictionary(language).gm.title} · AI Dungeon Master`

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <StringsContext value={dictionary(language)}>
      {gameMaster ? <GameMasterView /> : <App />}
    </StringsContext>
  </StrictMode>,
)
