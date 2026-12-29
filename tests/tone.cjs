function tone(hz) {
  const wav = Buffer.alloc(44 + 32000)
  wav.write('RIFF')
  wav.writeUInt32LE(wav.length - 8, 4)
  wav.write('WAVEfmt ', 8)
  wav.writeUInt32LE(16, 16)
  wav.writeUInt16LE(1, 20)
  wav.writeUInt16LE(1, 22)
  wav.writeUInt32LE(16000, 24)
  wav.writeUInt32LE(32000, 28)
  wav.writeUInt16LE(2, 32)
  wav.writeUInt16LE(16, 34)
  wav.write('data', 36)
  wav.writeUInt32LE(32000, 40)
  for (let i = 0; i < 16000; i++)
    wav.writeInt16LE(3000 * Math.sin(2 * Math.PI * hz * i / 16000), 44 + i * 2)
  return wav
}


module.exports = tone
