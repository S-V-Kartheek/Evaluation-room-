import React, { useEffect, useState } from 'react';
import { ThemeProvider } from './context/ThemeContext';
import CaseForm from './components/CaseForm';
import SimulationRoom from './components/SimulationRoom';
import Results from './components/Results';

type AppState = 'form' | 'simulation' | 'ending' | 'results';

function App() {
  const [state, setState] = useState<AppState>('form');
  const [sessionId, setSessionId] = useState<string>('');

  const handleCaseCreated = (id: string) => {
    setSessionId(id);
    setState('simulation');
  };

  const handleEndSimulation = () => {
    setState('ending');
  };

  const handleNewCase = () => {
    setSessionId('');
    setState('form');
  };

  return (
    <ThemeProvider>
      {state === 'form' && <CaseForm onCaseCreated={handleCaseCreated} />}
      {state === 'simulation' && (
        <SimulationRoom sessionId={sessionId} onEndSimulation={handleEndSimulation} />
      )}
      {state === 'ending' && (
        <EndSplash onDone={() => setState('results')} />
      )}
      {state === 'results' && (
        <Results sessionId={sessionId} onNewCase={handleNewCase} />
      )}
    </ThemeProvider>
  );
}

function EndSplash({ onDone }: { onDone: () => void }) {
  useEffect(() => {
    const t = setTimeout(onDone, 1000); // show for ~1s
    return () => clearTimeout(t);
  }, [onDone]);

  return (
    <div className="fixed inset-0 z-50 flex flex-col items-center justify-center bg-black">
      <div className="rounded-full overflow-hidden" style={{ width: 'min(90vw, 90vh)', height: 'min(90vh, 90vw)' }}>
        {/* eslint-disable-next-line react/no-unknown-property */}
        <dotlottie-player
          src="/justice-hummer-black.lottie"
          background="transparent"
          style={{ width: '100%', height: '100%' }}
          autoplay
        ></dotlottie-player>
      </div>
      <div className="mt-6 text-white text-5xl sm:text-6xl font-extrabold tracking-wide drop-shadow-lg">
        Verdict
      </div>
    </div>
  );
}

export default App;
