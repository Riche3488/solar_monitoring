export default function RatioToggle({ showRatio, setShowRatio }) {
  return (
    <label className="inline-flex min-h-9 cursor-pointer items-center gap-2 text-sm text-gray-300">
      <input
        type="checkbox"
        checked={showRatio}
        onChange={event => setShowRatio(event.target.checked)}
        className="size-4 accent-blue-500"
      />
      비율 표시
    </label>
  )
}
