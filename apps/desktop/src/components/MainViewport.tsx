import React, { useState, useEffect, useMemo } from 'react'
import Header from './Header'
import AcquisitionViewport from './viewports/AcquisitionViewport'
import StartupViewport from './viewports/StartupViewport'
import StimulusGenerationViewport from './viewports/StimulusGenerationViewport'
import AnalysisViewport from './viewports/AnalysisViewport'
import useStimulusPresentation from '../hooks/useStimulusPresentation'
import { useParameters } from '../hooks/useParameters'
import type { ISIMessage } from '../types/ipc-messages'
import type { HealthMessage } from '../types/electron'

interface MainViewportProps {
  sendCommand?: (command: ISIMessage) => Promise<{ success: boolean; error?: string }>
  parameterState: ReturnType<typeof useParameters>
  systemStateStr?: string
  displayText?: string
  isReady?: boolean
  isError?: boolean
  errorMessage?: string | null
  connectionError?: string
  healthSnapshot?: HealthMessage | null
  lastSyncMessage?: any
  isExperimentRunning?: boolean
  currentProgress?: number
}

const MainViewport: React.FC<MainViewportProps> = ({
  sendCommand,
  parameterState,
  systemStateStr = 'initializing',
  displayText = 'Initializing...',
  isReady = false,
  isError = false,
  errorMessage = null,
  connectionError,
  healthSnapshot,
  lastSyncMessage,
  isExperimentRunning = false,
  currentProgress = 0
}) => {
  const [activeTab, setActiveTab] = useState<'camera' | 'stimulus' | 'analysis'>('stimulus')
  const [showStartupPause, setShowStartupPause] = useState(false)

  // Shared frame display state across all viewports
  const [sharedDirection, setSharedDirection] = useState<'LR' | 'RL' | 'TB' | 'BT'>('LR')
  const [sharedFrameIndex, setSharedFrameIndex] = useState(0)
  const [sharedShowBarMask, setSharedShowBarMask] = useState(false)

  // Use parameter manager to get all parameters
  const {
    cameraParams,
    stimulusParams,
    monitorParams,
    acquisitionParams,
    analysisParams
  } = parameterState

  const systemContext = useMemo(() => ({
    isConnected: isReady,
    isExperimentRunning,
    currentProgress,
    hardwareStatus: healthSnapshot?.hardware_status ?? {},
  }), [isReady, isExperimentRunning, healthSnapshot, currentProgress])

  // Use stimulus presentation hook for second window functionality
  const {
    isPresenting,
    isPresentationWindowOpen,
    hasSecondaryMonitor,
    openPresentationWindow,
    closePresentationWindow,
    togglePresentationWindow
  } = useStimulusPresentation({
    monitorParams,
    sendCommand,
    systemState: systemContext
  })

  // Handle startup completion pause
  useEffect(() => {
    if (systemStateStr === 'system-ready' && !showStartupPause) {
      setShowStartupPause(true)

      // Transition immediately - no artificial delay
      const pauseTimer = setTimeout(() => {
        setShowStartupPause(false)
      }, 0)

      return () => clearTimeout(pauseTimer)
    }
  }, [systemStateStr, showStartupPause])

  const renderCameraView = (isActive: boolean) => (
    <AcquisitionViewport
      className="w-full h-full"
      cameraParams={cameraParams}
      stimulusParams={stimulusParams}
      monitorParams={monitorParams}
      acquisitionParams={acquisitionParams}
      sendCommand={sendCommand}
      systemState={systemContext}
      sharedDirection={sharedDirection}
      sharedFrameIndex={sharedFrameIndex}
      sharedShowBarMask={sharedShowBarMask}
      isActive={isActive}
    />
  )

  const renderStimulusGeneration = (isActive: boolean) => (
    <StimulusGenerationViewport
      className="w-full h-full"
      stimulusParams={stimulusParams}
      monitorParams={monitorParams}
      acquisitionParams={acquisitionParams}
      sendCommand={sendCommand}
      systemState={systemContext}
      sharedDirection={sharedDirection}
      sharedFrameIndex={sharedFrameIndex}
      sharedShowBarMask={sharedShowBarMask}
      onDirectionChange={setSharedDirection}
      onFrameIndexChange={setSharedFrameIndex}
      onShowBarMaskChange={setSharedShowBarMask}
      isActive={isActive}
    />
  )

  const renderAnalysisView = (isActive: boolean) => (
    <AnalysisViewport
      className="w-full h-full"
      systemState={systemContext}
      sendCommand={sendCommand}
      lastMessage={lastSyncMessage}
      analysisParams={analysisParams}
    />
  )

  return (
    <div className="flex-1 flex flex-col">
      {/* Header with Navigation and Status */}
      <Header
        activeTab={activeTab}
        onTabChange={setActiveTab}
        isExperimentRunning={isExperimentRunning}
        healthSnapshot={healthSnapshot}
      />

      {/* Tab Content */}
      <div className="flex-1 p-4 relative">
        {!isReady || showStartupPause ? (
          <StartupViewport
            className="flex-1"
            systemState={systemStateStr}
            displayText={displayText}
            isReady={isReady}
            isError={isError}
            errorMessage={errorMessage}
            connectionError={connectionError}
          />
        ) : (
          <>
            {/* Render all viewports at once - use absolute positioning to overlay them */}
            {/* Only the active viewport is visible and subscribes to frame data */}
            <div
              className="absolute inset-0"
              style={{
                visibility: activeTab === 'camera' ? 'visible' : 'hidden',
                zIndex: activeTab === 'camera' ? 1 : 0
              }}
            >
              {renderCameraView(activeTab === 'camera')}
            </div>
            <div
              className="absolute inset-0"
              style={{
                visibility: activeTab === 'stimulus' ? 'visible' : 'hidden',
                zIndex: activeTab === 'stimulus' ? 1 : 0
              }}
            >
              {renderStimulusGeneration(activeTab === 'stimulus')}
            </div>
            <div
              className="absolute inset-0"
              style={{
                visibility: activeTab === 'analysis' ? 'visible' : 'hidden',
                zIndex: activeTab === 'analysis' ? 1 : 0
              }}
            >
              {renderAnalysisView(activeTab === 'analysis')}
            </div>
          </>
        )}
      </div>
    </div>
  )
}

export default MainViewport