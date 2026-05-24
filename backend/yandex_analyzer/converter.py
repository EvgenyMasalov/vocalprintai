import subprocess
import os
import tempfile
import asyncio

class AudioConverter:
    def __init__(self, ffmpeg_path="ffmpeg"):
        self.ffmpeg_path = ffmpeg_path

    async def convert_to_wav(self, input_path, sample_rate=22050):
        """
        Convert any audio file to WAV format using FFmpeg asynchronously.
        Returns the path to the converted WAV file, or None if conversion fails.
        """
        if not input_path or not os.path.exists(input_path):
            print("Invalid input path for conversion.")
            return None

        # Create a temporary file for the output
        fd, output_path = tempfile.mkstemp(suffix=".wav", prefix="converted_")
        os.close(fd)

        # Build FFmpeg command
        # -y: overwrite
        # -i: input
        # -ar: audio rate
        # -ac: audio channels (1 for mono, simpler for analysis)
        command = [
            self.ffmpeg_path,
            "-y",
            "-i", input_path,
            "-ar", str(sample_rate),
            "-ac", "1",
            output_path
        ]

        try:
            # Run FFmpeg asynchronously
            process = await asyncio.create_subprocess_exec(
                *command,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            stdout, stderr = await process.communicate()

            if process.returncode != 0:
                print(f"FFmpeg error: {stderr.decode()}")
                if os.path.exists(output_path):
                    os.remove(output_path)
                return None

            return output_path
        except Exception as e:
            print(f"Subprocess error during conversion: {e}")
            if os.path.exists(output_path):
                os.remove(output_path)
            return None

if __name__ == "__main__":
    # Note: Requires ffmpeg installed
    converter = AudioConverter()
    # path = converter.convert_to_wav("test.webm")
    # print(f"WAV path: {path}")
