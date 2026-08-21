/**
 * Voice Service - 语音识别与合成服务
 * 集成 Web Speech API 实现语音交互
 * @version 1.0.0
 */

class VoiceService {
  constructor() {
    // 兼容性处理
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    
    if (!SpeechRecognition) {
      this.isSupported = false;
      console.warn('[VoiceService] Browser does not support speech recognition');
      return;
    }
    
    this.isSupported = true;
    this.recognition = new SpeechRecognition();
    this.synthesizer = window.speechSynthesis;
    
    // 识别配置
    this.recognition.lang = 'zh-CN';       // Chinese
    this.recognition.continuous = false;  // Single recognition
    this.recognition.interimResults = true; // Show interim results
    this.recognition.maxAlternatives = 1;
    
    // State
    this.isListening = false;
    this.isSpeaking = false;
    
    // Callbacks
    this.onResultCallback = null;
    this.onErrorCallback = null;
    this.onStatusChangeCallback = null;
    
    // Preload voices
    this._voices = [];
    this._loadVoices();
    
    this._setupRecognitionHandlers();
  }
  
  /**
   * Load available voices
   */
  _loadVoices() {
    const loadVoices = () => {
      this._voices = this.synthesizer?.getVoices() || [];
    };
    
    loadVoices();
    if (this.synthesizer) {
      this.synthesizer.onvoiceschanged = loadVoices;
    }
  }
  
  /**
   * Setup recognition event handlers
   */
  _setupRecognitionHandlers() {
    // Start recognition
    this.recognition.onstart = () => {
      this.isListening = true;
      this._notifyStatusChange('listening');
      console.log('[VoiceService] Recognition started');
    };
    
    // Recognition result
    this.recognition.onresult = (event) => {
      const results = Array.from(event.results);
      const transcripts = results.map(r => r[0].transcript).join('');
      const isFinal = event.results[event.results.length - 1].isFinal;
      
      console.log('[VoiceService] Recognition result:', transcripts, 'isFinal:', isFinal);
      this.onResultCallback?.(transcripts, isFinal);
    };
    
    // Recognition end
    this.recognition.onend = () => {
      this.isListening = false;
      this._notifyStatusChange('idle');
      console.log('[VoiceService] Recognition ended');
    };
    
    // Recognition error
    this.recognition.onerror = (event) => {
      console.error('[VoiceService] Recognition error:', event.error);
      this.isListening = false;
      this._notifyStatusChange('error');
      this.onErrorCallback?.(event.error);
    };
    
    // No match
    this.recognition.onnomatch = () => {
      console.warn('[VoiceService] No speech match');
      this.onResultCallback?.('未识别到有效语音，请重试', true);
    };
  }
  
  /**
   * Start voice recognition
   * @returns {boolean} Success status
   */
  startListening() {
    if (!this.isSupported) {
      this.onErrorCallback?.('browser_not_supported');
      return false;
    }
    
    if (this.isListening) {
      console.warn('[VoiceService] Already listening');
      return false;
    }
    
    try {
      // Stop previous recognition
      this.recognition.stop();
      // Start new recognition
      this.recognition.start();
      return true;
    } catch (error) {
      console.error('[VoiceService] Failed to start recognition:', error);
      return false;
    }
  }
  
  /**
   * Stop voice recognition
   */
  stopListening() {
    if (this.isListening) {
      this.recognition.stop();
    }
  }
  
  /**
   * Text-to-Speech synthesis
   * @param {string} text - Text to speak
   * @param {object} options - Configuration options
   */
  speak(text, options = {}) {
    if (!this.synthesizer) {
      console.warn('[VoiceService] Speech synthesis not supported');
      return;
    }
    
    // Cancel previous speech
    this.synthesizer.cancel();
    
    const utterance = new SpeechSynthesisUtterance(text);
    
    // Configuration
    utterance.lang = options.lang || 'zh-CN';
    utterance.rate = options.rate || 1.0;    // 0.1-10
    utterance.pitch = options.pitch || 1.0;   // 0-2
    utterance.volume = options.volume || 1.0; // 0-1
    
    // Try to select Chinese voice
    const zhVoice = this._voices.find(v => v.lang.includes('zh'));
    if (zhVoice) {
      utterance.voice = zhVoice;
    }
    
    // Event handlers
    utterance.onstart = () => {
      this.isSpeaking = true;
      this._notifyStatusChange('speaking');
      console.log('[VoiceService] Speech started');
    };
    
    utterance.onend = () => {
      this.isSpeaking = false;
      this._notifyStatusChange('idle');
      console.log('[VoiceService] Speech ended');
    };
    
    utterance.onerror = (event) => {
      console.error('[VoiceService] Speech error:', event.error);
      this.isSpeaking = false;
      this._notifyStatusChange('error');
    };
    
    // Start speaking
    this.synthesizer.speak(utterance);
  }
  
  /**
   * Stop speaking
   */
  stopSpeaking() {
    if (this.synthesizer) {
      this.synthesizer.cancel();
      this.isSpeaking = false;
    }
  }
  
  /**
   * Check browser support
   * @returns {object} Support status
   */
  checkSupport() {
    return {
      recognition: !!window.SpeechRecognition || !!window.webkitSpeechRecognition,
      synthesis: 'speechSynthesis' in window
    };
  }
  
  /**
   * Enable continuous recognition mode
   */
  enableContinuousMode() {
    this.recognition.continuous = true;
    this.recognition.interimResults = true;
  }
  
  /**
   * Disable continuous recognition mode
   */
  disableContinuousMode() {
    this.recognition.continuous = false;
    this.recognition.interimResults = true;
  }
  
  /**
   * Set recognition language
   * @param {string} lang - Language code (e.g., 'zh-CN', 'en-US')
   */
  setLanguage(lang) {
    this.recognition.lang = lang;
  }
  
  /**
   * Check if currently listening
   * @returns {boolean}
   */
  getListening() {
    return this.isListening;
  }
  
  /**
   * Check if currently speaking
   * @returns {boolean}
   */
  getSpeaking() {
    return this.isSpeaking;
  }
  
  // Callback setters
  onResult(callback) { this.onResultCallback = callback; }
  onError(callback) { this.onErrorCallback = callback; }
  onStatusChange(callback) { this.onStatusChangeCallback = callback; }
  
  _notifyStatusChange(status) {
    this.onStatusChangeCallback?.(status);
  }
}

// Export for module usage
if (typeof module !== 'undefined' && module.exports) {
  module.exports = VoiceService;
}
