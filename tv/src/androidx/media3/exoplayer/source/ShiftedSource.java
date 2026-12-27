package androidx.media3.exoplayer.source;

import androidx.media3.exoplayer.upstream.Allocator;

/** Le même film, avancé ou retardé. Rangé ici parce que Media3 garde TimeOffsetMediaPeriod pour lui. */
public final class ShiftedSource extends WrappingMediaSource {
    private final long offsetUs;

    public ShiftedSource(MediaSource source, long offsetUs) {
        super(source);
        this.offsetUs = offsetUs;
    }

    @Override
    public MediaPeriod createPeriod(MediaPeriodId id, Allocator allocator, long startPositionUs) {
        return new TimeOffsetMediaPeriod(mediaSource.createPeriod(id, allocator, startPositionUs - offsetUs), offsetUs);
    }

    @Override
    public void releasePeriod(MediaPeriod period) {
        mediaSource.releasePeriod(((TimeOffsetMediaPeriod) period).getWrappedMediaPeriod());
    }
}
