<template>
  <div class="voice-input-container">
    <!-- Microphone Button -->
    <button 
      class="voice-btn"
      :class="{ 
        'listening': status === 'listening',
        'speaking': status === 'speaking',
        'error': status === 'error',
        'disabled': !isSupported 
      }"
      @click="toggleVoice"
      :title="buttonTitle"
    >
      <span class="voice-icon" v-if="status !== 'listening'">
        <svg viewBox="0 0 24 24" fill="currentColor">
          <path d="M12 14c1.66 0 3-1.34 3-3V5c0-1.66-1.34-3-3-3S9 3.34 9 5v6c0 1.66 1.34 3 3 3z"/>
          <path d="M17 11c0 2.76-2.24 5-5 5s-5-2.24-5-5H5c0 3.53 2.61 6.43 6 6.92V21h2v-3.08c3.39-.49 6-3.39 6-6.92h-2z"/>
        </svg>
      </span>
      <span class="wave-animation" v-else>
        <span class="wave"></span>
        <span class="wave"></span>
        <span class="wave"></span>
      </span>
    </button>
    
    <!-- Status Text -->
    <span class="voice-status">{{ statusText }}</span>
    
    <!-- TTS Toggle -->
    <button 
      class="tts-toggle"
      :class="{ 'active': enableTTS }"
      @click="toggleTTS"
      :title="enableTTS ? '关闭语音播报' : '开启语音播报'"
    >
      <svg viewBox="0 0 24 24" fill="currentColor">
        <path v-if="enableTTS" d="M3 9v6h4l5 5V4L7 9H3zm13.5 3c0-1.77-1.02-3.29-2.5-4.03v8.05c1.48-.73 2.5-2.25 2.5-4.02zM14 3.23v2.06c2.89.86 5 3.54 5 6.71s-2.11 5.85-5 6.71v2.06c4.01-.91 7-4.49 7-8.77s-2.99-7.86-7-8.77z"/>
        <path v-else d="M16.5 12c0-1.77-1.02-3.29-2.5-4.03v2.21l2.45 2.45c.03-.2.05-.41.05-.63zm2.5 0c0 .94-.2 1.82-.54 2.64l1.51 1.51C20.63 14.91 21 13.5 21 12c0-4.28-2.99-7.86-7-8.77v2.06c2.89.86 5 3.54 5 6.71zM4.27 3L3 4.27 7.73 9H3v6h4l5 5v-6.73l4.25 4.25c-.67.52-1.42.93-2.25 1.18v2.06c1.38-.31 2.63-.95 3.69-1.81L19.73 21 21 19.73l-9-9L4.27 3zM12 4L9.91 6.09 12 8.18V4z"/>
      </svg>
    </button>
  </div>
</template>

<script>
import VoiceService from '@/services/voiceService';

export default {
  name: 'VoiceInput',
  
  props: {
    enableTTS: {
      type: Boolean,
      default: false
    }
  },
  
  emits: ['voice-result', 'tts-toggle', 'status-change'],
  
  data() {
    return {
      voiceService: null,
      status: 'idle',  // idle | listening | speaking | error
      isSupported: false
    };
  },
  
  computed: {
    statusText() {
      switch (this.status) {
        case 'listening': return '聆听中...';
        case 'speaking': return '播报中...';
        case 'error': return '语音出错';
        default: return '点击说话';
      }
    },
    buttonTitle() {
      if (!this.isSupported) return '浏览器不支持语音';
      if (this.status === 'listening') return '点击停止';
      return '点击说话';
    }
  },
  
  created() {
    this._initVoiceService();
  },
  
  beforeUnmount() {
    if (this.voiceService) {
      this.voiceService.stopListening();
      this.voiceService.stopSpeaking();
    }
  },
  
  methods: {
    _initVoiceService() {
      this.voiceService = new VoiceService();
      this.isSupported = this.voiceService.isSupported;
      
      if (this.voiceService.isSupported) {
        this.voiceService.onResult((transcript, isFinal) => {
          if (isFinal && transcript) {
            this.$emit('voice-result', transcript);
          }
        });
        
        this.voiceService.onError((error) => {
          console.error('Voice error:', error);
          if (error === 'not-allowed') {
            alert('请允许使用麦克风权限');
          }
          this.$emit('status-change', { type: 'error', error });
        });
        
        this.voiceService.onStatusChange((status) => {
          this.status = status;
          this.$emit('status-change', { type: 'status', status });
        });
      }
    },
    
    toggleVoice() {
      if (!this.isSupported) return;
      
      if (this.status === 'listening') {
        this.voiceService.stopListening();
      } else {
        this.voiceService.startListening();
      }
    },
    
    toggleTTS() {
      this.$emit('tts-toggle', !this.enableTTS);
    },
    
    /**
     * Speak text - called by parent component
     */
    speak(text) {
      if (this.enableTTS && this.voiceService && text) {
        this.voiceService.speak(text);
      }
    },
    
    /**
     * Check support status
     */
    checkSupport() {
      return this.voiceService?.checkSupport() || { recognition: false, synthesis: false };
    }
  }
};
</script>

<style scoped>
.voice-input-container {
  display: flex;
  align-items: center;
  gap: 8px;
}

.voice-btn {
  width: 44px;
  height: 44px;
  border-radius: 50%;
  border: none;
  background: linear-gradient(135deg, #4F46E5 0%, #6366F1 100%);
  color: white;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.2s ease;
  box-shadow: 0 2px 8px rgba(79, 70, 229, 0.3);
}

.voice-btn:hover:not(.disabled) {
  transform: scale(1.05);
  box-shadow: 0 4px 12px rgba(79, 70, 229, 0.4);
}

.voice-btn.listening {
  background: linear-gradient(135deg, #DC2626 0%, #EF4444 100%);
  box-shadow: 0 2px 8px rgba(220, 38, 38, 0.3);
  animation: pulse-ring 1.5s infinite;
}

.voice-btn.speaking {
  background: linear-gradient(135deg, #059669 0%, #10B981 100%);
  box-shadow: 0 2px 8px rgba(5, 150, 105, 0.3);
}

.voice-btn.error {
  background: linear-gradient(135deg, #D97706 0%, #F59E0B 100%);
}

.voice-btn.disabled {
  background: #9CA3AF;
  box-shadow: none;
  cursor: not-allowed;
}

.voice-icon svg {
  width: 22px;
  height: 22px;
}

.voice-status {
  font-size: 12px;
  color: #6B7280;
  min-width: 48px;
}

.tts-toggle {
  width: 32px;
  height: 32px;
  border-radius: 50%;
  border: 2px solid #E5E7EB;
  background: white;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.2s;
}

.tts-toggle:hover {
  border-color: #4F46E5;
}

.tts-toggle.active {
  background: linear-gradient(135deg, #059669 0%, #10B981 100%);
  border-color: #059669;
  color: white;
}

.tts-toggle svg {
  width: 16px;
  height: 16px;
}

/* Wave Animation */
.wave-animation {
  display: flex;
  align-items: center;
  gap: 3px;
  height: 20px;
}

.wave {
  width: 3px;
  height: 10px;
  background: white;
  border-radius: 2px;
  animation: wave 0.8s ease-in-out infinite;
}

.wave:nth-child(2) { animation-delay: 0.1s; }
.wave:nth-child(3) { animation-delay: 0.2s; }

@keyframes wave {
  0%, 100% { height: 6px; }
  50% { height: 16px; }
}

@keyframes pulse-ring {
  0%, 100% { box-shadow: 0 0 0 0 rgba(220, 38, 38, 0.4); }
  50% { box-shadow: 0 0 0 10px rgba(220, 38, 38, 0); }
}
</style>
