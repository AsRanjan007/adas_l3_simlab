// Application shell: assembles the top bar, left/right panels, the central
// bird's-eye view (with the takeover overlay) and the bottom panel.

import TopBar from './dashboard/TopBar'
import LeftPanel from './controls/LeftPanel'
import RightPanel from './dashboard/RightPanel'
import BottomPanel from './dashboard/BottomPanel'
import BirdsEyeView from './simulation/BirdsEyeView'
import TakeoverOverlay from './dashboard/TakeoverOverlay'
import { useSimulationSocket } from './services/socket'
import { useStore } from './stores/useStore'
import { kmh } from './theme'

export default function App() {
  useSimulationSocket()
  const s = useStore((st) => st.state)

  return (
    <div className="h-full flex flex-col">
      <TopBar />
      <main className="flex-1 min-h-0 grid grid-cols-[300px_1fr_320px] gap-3 p-3">
        <LeftPanel />

        <section className="min-h-0 flex flex-col gap-3">
          <div className="relative flex-1 min-h-0 card p-0 overflow-hidden">
            <BirdsEyeView />
            <TakeoverOverlay />
            {/* Speed HUD (top-centre, like the banner) */}
            <div className="absolute top-3 left-1/2 -translate-x-1/2 bg-panel/80 border border-edge rounded-lg px-4 py-1.5 text-center backdrop-blur">
              <div className="text-2xl font-bold leading-none">{kmh(s?.ego.velocity ?? 0)}</div>
              <div className="text-[10px] text-muted">km/h</div>
            </div>
            <div className="absolute bottom-3 left-3 text-[10px] text-muted">
              Software simulation — not for controlling a real vehicle.
            </div>
          </div>
        </section>

        <RightPanel />
      </main>
      <footer className="h-[210px] px-3 pb-3">
        <BottomPanel />
      </footer>
    </div>
  )
}
