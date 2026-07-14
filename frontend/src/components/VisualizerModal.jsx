import React, { useEffect } from 'react';

export default function VisualizerModal({ isOpen, onClose, image, brand }) {
  // Close on escape key
  useEffect(() => {
    const handleKeyDown = (e) => {
      if (e.key === 'Escape') {
        onClose();
      }
    };
    if (isOpen) {
      window.addEventListener('keydown', handleKeyDown);
    }
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen || !image) return null;

  return (
    <div 
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-sm"
      onClick={onClose}
    >
      <div 
        className="relative max-w-5xl max-h-[90vh] w-full flex flex-col items-center justify-center bg-zinc-900 rounded-lg shadow-2xl overflow-hidden border border-zinc-700"
        onClick={e => e.stopPropagation()}
      >
        <div className="absolute top-0 w-full p-4 flex justify-between items-center bg-gradient-to-b from-black/60 to-transparent z-10 pointer-events-none">
          <h3 className="text-white font-medium text-lg pointer-events-auto shadow-sm">
            {brand ? `${brand} - Match Visualization` : 'Match Visualization'}
          </h3>
          <button 
            onClick={onClose}
            className="text-zinc-300 hover:text-white bg-black/40 hover:bg-black/60 rounded-full p-2 transition-colors pointer-events-auto"
            title="Close (Esc)"
          >
            <svg xmlns="http://www.w3.org/2000/svg" className="h-6 w-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>
        
        <div className="w-full h-full p-4 pt-16 overflow-auto flex justify-center items-center">
          <img 
            src={image} 
            alt="Visualization" 
            className="max-w-full max-h-[80vh] object-contain rounded"
          />
        </div>
      </div>
    </div>
  );
}
