import { useState } from 'react';
import VisualizerModal from './VisualizerModal';
import ScoreRing from './ScoreRing';

function ImageGridItem({ img, index, brandName, onOpenVisualizer }) {
  const [activeViz, setActiveViz] = useState(null); // null, 'sift', 'canny'
  
  const hasSift = !!img.visualization;
  const hasCanny = !!img.canny_visualization;
  const showViz = activeViz && (hasSift || hasCanny);
  
  const currentImageSrc = 
    activeViz === 'sift' && hasSift ? img.visualization :
    activeViz === 'canny' && hasCanny ? img.canny_visualization :
    img.url;

  return (
    <div className="group relative flex flex-col items-center p-4 rounded-xl backdrop-blur-md bg-white/[0.02] border border-white/10 shadow-xl transition-all duration-500 ease-out hover:-translate-y-1 hover:shadow-2xl hover:shadow-emerald-900/20 hover:border-emerald-500/30 hover:bg-white/[0.04] overflow-hidden">
      
      {/* Background Glow */}
      <div className="absolute inset-0 bg-gradient-to-br from-emerald-500/5 via-transparent to-transparent opacity-0 group-hover:opacity-100 transition-opacity duration-500 pointer-events-none" />

      {/* Top Controls Overlay */}
      <div className="w-full flex justify-between items-start mb-3 z-10">
        
        {/* Score Ring */}
        <div className="flex-shrink-0" title={`Confidence: ${img.confidence ? Math.round(img.confidence * 100) : 0}%`}>
          {img.confidence !== undefined && (
             <ScoreRing confidence={img.confidence} size="small" />
          )}
        </div>

        {/* Visualization Toggles */}
        {(hasSift || hasCanny) && (
          <div className="flex gap-1 bg-black/40 backdrop-blur p-1 rounded-lg border border-white/5 shadow-inner">
            {hasSift && (
              <button
                onClick={() => setActiveViz(activeViz === 'sift' ? null : 'sift')}
                className={`px-2.5 py-1 rounded-md text-[9px] font-bold tracking-wider uppercase transition-all duration-300
                  ${activeViz === 'sift' 
                    ? 'bg-blue-500/20 text-blue-400 shadow-[0_0_10px_rgba(59,130,246,0.3)]' 
                    : 'text-zinc-500 hover:text-zinc-300 hover:bg-white/5'}`}
              >
                SIFT
              </button>
            )}
            {hasCanny && (
              <button
                onClick={() => setActiveViz(activeViz === 'canny' ? null : 'canny')}
                className={`px-2.5 py-1 rounded-md text-[9px] font-bold tracking-wider uppercase transition-all duration-300
                  ${activeViz === 'canny' 
                    ? 'bg-cyan-500/20 text-cyan-400 shadow-[0_0_10px_rgba(6,182,212,0.3)]' 
                    : 'text-zinc-500 hover:text-zinc-300 hover:bg-white/5'}`}
              >
                Canny
              </button>
            )}
          </div>
        )}
      </div>

      {/* Image Display */}
      <div 
        className={`relative w-full flex justify-center items-center h-36 rounded-lg p-2 transition-all duration-500 ${showViz ? 'cursor-zoom-in bg-black/60 shadow-inner' : ''}`}
        onClick={() => {
          if (showViz) onOpenVisualizer(currentImageSrc);
        }}
      >
        {img.type === 'svg' && !showViz ? (
          <div dangerouslySetInnerHTML={{ __html: img.svgContent }} className="w-20 h-20 drop-shadow-lg transition-transform duration-700 group-hover:scale-[1.05]" />
        ) : (
          <img 
            src={currentImageSrc} 
            alt={img.caption || `Logo ${index}`} 
            className="max-h-full max-w-full object-contain drop-shadow-xl transition-transform duration-700 group-hover:scale-[1.05]" 
            onError={(e) => { e.target.style.display = 'none'; }}
          />
        )}
      </div>

      {/* SIFT Stats Dashboard */}
      <div className={`w-full overflow-hidden transition-all duration-500 ease-in-out ${activeViz === 'sift' && img.sift_stats ? 'max-h-24 opacity-100 mt-4' : 'max-h-0 opacity-0 mt-0'}`}>
        {img.sift_stats && (
          <div className="grid grid-cols-2 gap-2 text-[9px] font-mono text-zinc-500 bg-black/50 p-2.5 rounded-lg border border-white/5 shadow-inner">
            <div className="flex flex-col"><span className="text-[8px] uppercase tracking-wider opacity-60">REF KP</span><span className="text-zinc-300 text-[10px] font-semibold">{img.sift_stats.kp_reference}</span></div>
            <div className="flex flex-col"><span className="text-[8px] uppercase tracking-wider opacity-60">QRY KP</span><span className="text-zinc-300 text-[10px] font-semibold">{img.sift_stats.kp_query}</span></div>
            <div className="flex flex-col"><span className="text-[8px] uppercase tracking-wider opacity-60">GOOD</span><span className="text-zinc-300 text-[10px] font-semibold">{img.sift_stats.lowe_matches}</span></div>
            <div className="flex flex-col"><span className="text-[8px] uppercase tracking-wider opacity-60">INLIERS</span><span className={`text-[10px] font-semibold ${img.sift_stats.ransac_inliers >= 8 ? 'text-emerald-400 drop-shadow-[0_0_5px_rgba(52,211,153,0.5)]' : 'text-rose-400'}`}>{img.sift_stats.ransac_inliers}</span></div>
          </div>
        )}
      </div>

      {/* Permanent Metrics Footer */}
      <div className="w-full mt-3 pt-3 border-t border-white/5">
        <div className="grid grid-cols-3 gap-1 text-[9px] font-mono text-zinc-500 text-center">
          <div className="flex flex-col items-center">
            <span className="text-[8px] uppercase tracking-wider opacity-60 mb-0.5">SIFT Score</span>
            <span className="text-emerald-400/90 font-semibold">
              {img.match_details?.sift_score != null ? `${(img.match_details.sift_score * 100).toFixed(0)}%` : '—'}
            </span>
          </div>
          <div className="flex flex-col items-center border-l border-white/5">
            <span className="text-[8px] uppercase tracking-wider opacity-60 mb-0.5">ORB Score</span>
            <span className="text-cyan-400/90 font-semibold">
              {img.match_details?.orb_score ?? 0}
            </span>
          </div>
          <div className="flex flex-col items-center border-l border-white/5">
            <span className="text-[8px] uppercase tracking-wider opacity-60 mb-0.5">RANSAC</span>
            <span className="text-amber-400/90 font-semibold">
              {img.sift_stats?.ransac_inliers ?? (img.match_details?.sift_inliers ?? 0)}
            </span>
          </div>
        </div>
      </div>

      {/* Source Footer */}
      <div className="w-full mt-2 pt-2 border-t border-white/5 flex justify-between items-center text-[10px] font-medium text-zinc-500 z-10">
        <span className="truncate w-full text-center tracking-wide" title={img.source}>{img.source}</span>
      </div>
    </div>
  );
}

export default function ImageGrid({ images, categoryStats, brandName }) {
  const [visualizerOpen, setVisualizerOpen] = useState(false);
  const [visualizerImage, setVisualizerImage] = useState(null);

  if (!images || images.length === 0) return null;
  
  const datasetImages = images.filter(img => img.source === 'LogoDet-3K Dataset' || img.source === 'Dataset Cache');
  const apiImages = images.filter(img => img.source !== 'LogoDet-3K Dataset' && img.source !== 'Dataset Cache');

  return (
    <div className="space-y-12 animate-fade-in-up">
      {datasetImages.length > 0 && (
        <div className="space-y-6">
          <div className="flex items-center gap-3 border-b border-emerald-900/30 pb-3">
            <div className="w-8 h-8 rounded-lg bg-emerald-500/10 border border-emerald-500/20 flex items-center justify-center">
              <svg width="16" height="16" fill="none" viewBox="0 0 24 24" stroke="currentColor" className="text-emerald-400" strokeWidth={2.5}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M19 11H5m14 0a2 2 0 012 2v6a2 2 0 01-2 2H5a2 2 0 01-2-2v-6a2 2 0 012-2m14 0V9a2 2 0 00-2-2M5 11V9a2 2 0 012-2m0 0V5a2 2 0 012-2h6a2 2 0 012 2v2M7 7h10" />
              </svg>
            </div>
            <h3 className="text-xl font-bold tracking-tight text-white drop-shadow-md">
              Dataset Matches
            </h3>
            <span className="ml-2 px-2.5 py-0.5 rounded-full bg-emerald-500/10 text-emerald-400 text-xs font-bold border border-emerald-500/20">
              {datasetImages.length}
            </span>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-6">
            {datasetImages.map((img, i) => (
              <ImageGridItem 
                key={`dataset-${i}`} 
                img={img} 
                index={i} 
                brandName={brandName}
                onOpenVisualizer={(src) => {
                  setVisualizerImage(src);
                  setVisualizerOpen(true);
                }}
              />
            ))}
          </div>
        </div>
      )}

      {apiImages.length > 0 && (
        <div className="space-y-6">
          <div className="flex items-center gap-3 border-b border-blue-900/30 pb-3">
            <div className="w-8 h-8 rounded-lg bg-blue-500/10 border border-blue-500/20 flex items-center justify-center">
              <svg width="16" height="16" fill="none" viewBox="0 0 24 24" stroke="currentColor" className="text-blue-400" strokeWidth={2.5}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M21 12a9 9 0 01-9 9m9-9a9 9 0 00-9-9m9 9H3m9 9a9 9 0 01-9-9m9 9c1.657 0 3-4.03 3-9s-1.343-9-3-9m0 18c-1.657 0-3-4.03-3-9s1.343-9 3-9m-9 9a9 9 0 019-9" />
              </svg>
            </div>
            <h3 className="text-xl font-bold tracking-tight text-white drop-shadow-md">
              API Matches
            </h3>
            <span className="ml-2 px-2.5 py-0.5 rounded-full bg-blue-500/10 text-blue-400 text-xs font-bold border border-blue-500/20">
              {apiImages.length}
            </span>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-6">
            {apiImages.map((img, i) => (
              <ImageGridItem 
                key={`api-${i}`} 
                img={img} 
                index={i} 
                brandName={brandName}
                onOpenVisualizer={(src) => {
                  setVisualizerImage(src);
                  setVisualizerOpen(true);
                }}
              />
            ))}
          </div>
        </div>
      )}

      <VisualizerModal
        isOpen={visualizerOpen}
        onClose={() => { setVisualizerOpen(false); setVisualizerImage(null) }}
        image={visualizerImage}
        brand={brandName}
      />
    </div>
  )
}
