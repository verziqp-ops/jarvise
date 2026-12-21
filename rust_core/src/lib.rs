//! Pure bounded frame comparison. No OS input, filesystem, or network.
const WIDTH: usize = 320;
const HEIGHT: usize = 180;
const BYTES: usize = WIDTH * HEIGHT * 3;
const COLS: usize = 8;
const ROWS: usize = 6;
const TILES: usize = COLS * ROWS;

fn counts(before: &[u8], after: &[u8]) -> [u32; TILES] {
    let mut result = [0; TILES];
    for (index, (a, b)) in before.chunks_exact(3).zip(after.chunks_exact(3)).enumerate() {
        if a.iter().zip(b).any(|(&x, &y)| x.abs_diff(y) >= 25) {
            let x = index % WIDTH;
            let y = index / WIDTH;
            result[(y / (HEIGHT / ROWS)) * COLS + x / (WIDTH / COLS)] += 1;
        }
    }
    result
}

#[no_mangle]
pub extern "C" fn jarvis_core_abi() -> u32 { 2 }

/// # Safety
/// Non-null pointers must reference readable buffers of the specified length.
/// Output must reference 48 writable u32s, disjoint from input buffers.
#[no_mangle]
pub unsafe extern "C" fn jarvis_tile_counts(
    before: *const u8, after: *const u8, len: usize,
    output: *mut u32, output_len: usize,
) -> i32 {
    if before.is_null() || after.is_null() || output.is_null() || len != BYTES || output_len != TILES {
        return -1;
    }
    let a = unsafe { std::slice::from_raw_parts(before, len) };
    let b = unsafe { std::slice::from_raw_parts(after, len) };
    let result = counts(a, b);
    unsafe { std::ptr::copy_nonoverlapping(result.as_ptr(), output, TILES) };
    0
}

// Bound the ABI to at most 4 megapixels. No allocation or mutation of inputs.
const MAX_PIXELS: usize = 4 * 1024 * 1024;

fn channel_sums(a: &[u8], b: &[u8]) -> [u64; 3] {
    let mut sums = [0u64; 3];
    for (x, y) in a.chunks_exact(3).zip(b.chunks_exact(3)) {
        for c in 0..3 {
            sums[c] += u64::from(x[c].abs_diff(y[c]));
        }
    }
    sums
}

/// # Safety
/// Inputs must point to readable buffers of len bytes; output must point
/// to three writable u64s, disjoint from the input buffers.
#[no_mangle]
pub unsafe extern "C" fn jarvis_rgb_sums(
    before: *const u8, after: *const u8, len: usize,
    output: *mut u64, output_len: usize,
) -> i32 {
    if before.is_null() || after.is_null() || output.is_null() ||
        len == 0 || len % 3 != 0 || len / 3 > MAX_PIXELS || output_len != 3 {
        return -1;
    }
    let a = unsafe { std::slice::from_raw_parts(before, len) };
    let b = unsafe { std::slice::from_raw_parts(after, len) };
    let sums = channel_sums(a, b);
    unsafe { std::ptr::copy_nonoverlapping(sums.as_ptr(), output, 3) };
    0
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn rgb_sums_are_channel_specific_and_symmetric() {
        let a = [0, 10, 255, 100, 20, 30];
        let b = [20, 0, 0, 90, 40, 30];
        assert_eq!(channel_sums(&a, &b), [30, 30, 255]);
        assert_eq!(channel_sums(&b, &a), [30, 30, 255]);
        assert_eq!(channel_sums(&a, &a), [0, 0, 0]);
    }

    #[test]
    fn rgb_abi_rejects_invalid_lengths() {
        let a = [0u8; 6];
        let mut out = [0u64; 3];
        unsafe {
            assert_eq!(jarvis_rgb_sums(a.as_ptr(), a.as_ptr(), 0, out.as_mut_ptr(), 3), -1);
            assert_eq!(jarvis_rgb_sums(a.as_ptr(), a.as_ptr(), 5, out.as_mut_ptr(), 3), -1);
            assert_eq!(jarvis_rgb_sums(a.as_ptr(), a.as_ptr(), 6, out.as_mut_ptr(), 2), -1);
            assert_eq!(jarvis_rgb_sums(a.as_ptr(), a.as_ptr(), MAX_PIXELS * 3 + 3, out.as_mut_ptr(), 3), -1);
            assert_eq!(jarvis_rgb_sums(a.as_ptr(), a.as_ptr(), 6, out.as_mut_ptr(), 3), 0);
        }
        assert_eq!(out, [0; 3]);
    }

    #[test]
    fn threshold_and_tile_edges() {
        let a = vec![0; BYTES];
        let mut b = a.clone();
        b[0] = 24;
        b[1] = 25;
        b[40 * 3] = 255;
        b[BYTES-1] = 25;
        let c = counts(&a, &b);
        assert_eq!(c[0], 1);
        assert_eq!(c[1], 1);
        assert_eq!(c[47], 1);
        assert_eq!(c.iter().sum::<u32>(), 3);
        assert_eq!(counts(&a, &a), [0; TILES]);
    }
    #[test]
    fn invalid_abi_arguments_rejected() {
        let a = vec![0; BYTES];
        let mut out = [0u32; TILES];
        unsafe {
            assert_eq!(jarvis_tile_counts(a.as_ptr(), a.as_ptr(), 1, out.as_mut_ptr(), TILES), -1);
            assert_eq!(jarvis_tile_counts(std::ptr::null(), a.as_ptr(), BYTES, out.as_mut_ptr(), TILES), -1);
            assert_eq!(jarvis_tile_counts(a.as_ptr(), a.as_ptr(), BYTES, out.as_mut_ptr(), TILES), 0);
        }
    }
}
