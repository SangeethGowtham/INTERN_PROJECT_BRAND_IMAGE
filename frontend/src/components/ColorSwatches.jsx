export default function ColorSwatches({ colors, simpleIconColor }) {
  if ((!colors || colors.length === 0) && !simpleIconColor) return null;
  const allColors = simpleIconColor ? [simpleIconColor, ...(colors || [])] : colors;
  
  // Remove duplicates
  const uniqueColors = [...new Set(allColors)];

  return (
    <div className="space-y-4">
      <h3 className="text-xl font-semibold">Brand Colors</h3>
      <div className="flex flex-wrap gap-4">
        {uniqueColors.map((hex, i) => (
          <div key={i} className="flex flex-col items-center">
            <div className="w-12 h-12 rounded shadow-sm border border-zinc-700" style={{ backgroundColor: hex }}></div>
            <span className="text-xs text-zinc-400 mt-1 uppercase">{hex}</span>
          </div>
        ))}
      </div>
    </div>
  )
}
