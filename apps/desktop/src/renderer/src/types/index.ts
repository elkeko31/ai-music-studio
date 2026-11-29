export type TrackType = 'vocal' | 'instrument' | 'audio' | 'midi' | 'group'

export interface Note {
  id: string
  pitch: number       // MIDI note 0-127
  startTime: number   // in beats
  duration: number    // in beats
  velocity: number    // 0-127
  lyric?: string
}

export interface Track {
  id: string
  name: string
  type: TrackType
  color: string
  volume: number      // 0-1
  pan: number         // -1 to 1
  muted: boolean
  soloed: boolean
  clips: Clip[]
  voiceId?: string
  instrumentId?: string
  parentId?: string           // inside this group track (its sound goes through the group)
  collapsed?: boolean         // group tracks: children hidden in the Studio
  sends?: Record<string, number>          // return track id -> send level 0..1 (post fader)
  automation?: Partial<Record<AutoParam, AutoPoint[]>>
  showAutomation?: AutoParam | null       // older projects: the one automation lane that was open
  autoLanes?: AutoParam[]                 // the automation lanes shown below the track (volume and pan, sends)
  autoMin?: AutoParam[]                   // lanes made small (minimized)
  fx?: InsertFx[]                         // effects in the track (inserts), before the fader
  sound?: 'soft' | 'bass' | 'lead' | 'drums' | 'guitar' | 'eguitar' | 'keys' | '808'   // MIDI tracks: the built-in sound (see audio/synth.ts)
  program?: number                        // MIDI tracks: a General MIDI instrument of the sound pack (0-127, 128+ drum kits)
  reverb?: number                         // MIDI tracks with the sound pack: room (0..1), unset = by instrument
  midiFx?: InsertFx[]                     // MIDI tracks: MIDI effects (arpeggiators, chord tools …) before the VST instrument
  instrument?: InsertFx                   // MIDI tracks: a VST instrument (type 'vst') plays the notes instead of the built-in synth
  showFx?: boolean                        // the effects lane below the track is open
  takes?: TakeLane[]          // loop recording: one lane per pass (comping)
  showTakes?: boolean
  height?: number             // height of the track in the Studio (pixels), dragged at its lower edge
  armed?: boolean             // armed for recording (red button): recording goes to this track
  input?: 'stereo' | 'in1' | 'in2'   // audio tracks: what is recorded of the audio interface (see audio/recInput.ts)
  inputDevice?: string        // audio tracks: the input device (unset: the one of Settings → Audio)
}

// automated parameters: volume and pan of the track, and the send level to each return track ("send:<id>")
export type AutoParam = 'volume' | 'pan' | `send:${string}` | `fx:${string}:${string}`   // fx:<insert>:<VST parameter index or built-in key> (value 0..1)
export interface AutoPoint { beat: number; value: number }     // value: volume/send 0..1, pan -1..1

// an effect in a track (insert): a built-in effect, or a VST plugin ('vst', see audio/vst/host.ts)
export type InsertType = 'eq' | 'compressor' | 'delay' | 'reverb' | 'filter' | 'limiter' | 'saturation' | 'stereo' | 'dyneq' | 'vst'
export interface InsertFx {
  id: string
  type: InsertType
  on: boolean
  p: Record<string, number>               // the settings, see INSERT_PARAMS in audio/fx.ts (empty for a plugin)
  vst?: VstRef
  paramNames?: Record<string, string>     // VST: names of its automated parameters (index -> name), for the lanes
}

// a VST plugin in a project: which plugin (the host's description, so it can be loaded again) and its settings
export interface VstRef {
  pluginId: string                        // the host's identifier of the plugin (format, name, file)
  name: string
  vendor: string
  format: string                          // VST3 or VST2
  xml: string                             // the host's plugin description
  state?: string                          // the plugin's own settings (base64), saved with the project
  arch?: 'x64' | 'x86'                    // a 32-bit plugin runs in the 32-bit plugin host
}

export interface TakeLane { id: string; name: string; clips: Clip[] }

export interface WarpMarker { src: number; beat: number }        // file second `src` plays at clip beat `beat`

export interface Marker { id: string; beat: number; name: string; end?: number }   // `end`: a cycle marker
export interface TempoPoint { beat: number; bpm: number }
export interface SignaturePoint { bar: number; num: number; den: number }          // from this bar on (0 = first bar)

export interface ReturnTrack {
  id: string
  name: string
  effect: 'reverb' | 'delay'
  volume: number
  muted: boolean
  pan: number
  decay?: number              // reverb: seconds
  delayBeats?: number         // delay: in beats (0.5 = an eighth)
  feedback?: number           // delay: 0..0.9
}

export interface LoopRange { start: number; end: number; enabled: boolean }

export interface Clip {
  id: string
  startTime: number   // in beats
  duration: number    // in beats
  notes?: Note[]
  audioFile?: string
  offset?: number     // audio clips: seconds skipped at the start of the file (left trim)
  gain?: number       // audio clips: 0..2, default 1
  fadeIn?: number     // audio clips: fade-in length in beats
  fadeOut?: number    // audio clips: fade-out length in beats
  gridFirst?: number  // beat grid: time of the first beat in the FILE (seconds); with warpBpm it gives every beat of the clip
  warpBpm?: number    // synced samples: the tempo the file was made at; it is stretched to the project tempo
  tempoManual?: boolean       // warpBpm was corrected by hand: SYNC keeps it instead of measuring again
  warpMarkers?: WarpMarker[]   // timing of the audio bent by hand (Ableton warp markers)
  name?: string
  color?: string
}

export interface Project {
  id: string
  name: string
  bpm: number
  timeSignature: [number, number]
  sampleRate: number
  tracks: Track[]
  loop?: LoopRange
  markers?: Marker[]
  tempoMap?: TempoPoint[]          // tempo changes after beat 0 (beat 0 uses `bpm`)
  signatures?: SignaturePoint[]    // time signature changes after bar 0 (bar 0 uses `timeSignature`)
  returns?: ReturnTrack[]
  masterFx?: InsertFx[]            // effects on the master of the Studio (built-in or VST), after all tracks and returns
  countIn?: number                 // bars of clicks before recording starts
  punchIn?: boolean                // recording only keeps what lies inside the loop range
  punchOut?: boolean
  createdAt: string
  updatedAt: string
}

export interface Voice {
  id: string
  name: string
  language: string
  gender: 'male' | 'female' | 'neutral'
  category: string
  tags: string[]
  previewUrl?: string
}

export interface AIInstrument {
  id: string
  name: string
  category: string
  description: string
  tags: string[]
}

export type AIProvider = 'claude' | 'openai' | 'grok' | 'gemini' | 'ollama' | 'local'

export interface AIMessage {
  role: 'user' | 'assistant'
  content: string
  timestamp: number
}

export interface StemResult {
  vocals?: string
  drums?: string
  bass?: string
  other?: string
  piano?: string
  guitar?: string
}

export type View = 'audio-to-midi' | 'library' | 'timeline' | 'piano-roll' | 'mixer' | 'vocal-editor' | 'voice-lab' | 'instruments' | 'ai-chat' | 'stem-splitter' | 'video-composer' | 'create' | 'mastering' | 'karaoke' | 'cloud' | 'settings' | 'yue2'
