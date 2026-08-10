export function Shot({
  src,
  alt,
  caption,
  meta,
  className,
}: {
  src: string
  alt: string
  caption?: string
  meta?: string
  className?: string
}) {
  return (
    <figure className={className}>
      <div className="overflow-hidden rounded-xl border bg-[#0d0d0d] shadow-[0_1px_2px_rgba(0,0,0,0.04),0_18px_50px_-20px_rgba(0,0,0,0.28)]">
        <div className="flex items-center gap-3 border-b border-white/10 px-4 py-2.5">
          <div className="flex gap-1.5" aria-hidden>
            <span className="h-2.5 w-2.5 rounded-full bg-white/15" />
            <span className="h-2.5 w-2.5 rounded-full bg-white/15" />
            <span className="h-2.5 w-2.5 rounded-full bg-white/15" />
          </div>
          {meta && (
            <span className="truncate font-mono text-[11px] text-white/45">{meta}</span>
          )}
        </div>
        <img src={src} alt={alt} className="block w-full" loading="lazy" />
      </div>
      {caption && (
        <figcaption className="mt-3 text-center text-[13px] text-muted-foreground">
          {caption}
        </figcaption>
      )}
    </figure>
  )
}
