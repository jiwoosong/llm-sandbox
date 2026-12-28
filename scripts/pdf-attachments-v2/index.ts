// V2 resolves the model after prompt admission. The launcher supplies its vision capability.
import { Plugin } from '@opencode/plugin'
import pdfPlugin from '../pdf-attachments.mjs'

export default Plugin.define({
  id: 'dgx.pdf',
  async setup(ctx) {
    const convert = (await pdfPlugin())['chat.message']
    const model = { capabilities: { input: { image: ctx.options?.vision === true } } }
    await ctx.session.hook('prompt', async ({ prompt }) => {
      if (!prompt.files?.length) return
      const files = []
      for (const file of prompt.files) {
        const url = file.uri
        const localPDF = url.startsWith('file:') && /\.pdf$/i.test(new URL(url).pathname)
        if (!localPDF && !url.startsWith('data:application/pdf;base64,')) {
          files.push(file)
          continue
        }
        const output = { parts: [{ type: 'file', mime: 'application/pdf', filename: file.name, url }] }
        await convert({ model }, output)
        for (const part of output.parts) {
          if (part.type === 'text') prompt.text += '\n\n' + part.text
          else files.push({ uri: part.url, name: part.filename })
        }
      }
      prompt.files = files
    })
  },
})
