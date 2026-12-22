import { Game } from './Game.tsx'
import { StartScreen } from './StartScreen.tsx'
import { useTableStream } from './stream/useTableStream.ts'

// The table's page: the start screen while no session is running, the game
// while one is. The backend says which on the stream, so every open page moves
// from one to the other on its own.
function App() {
  const { state, connection } = useTableStream()
  return state.noSession ? (
    <StartScreen connection={connection} />
  ) : (
    <Game state={state} connection={connection} />
  )
}

export default App
