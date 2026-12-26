/** Static export → S3 + CloudFront. trailingSlash so /connect/ → connect/index.html; no image optimizer in a static export. */
export default { output: "export", trailingSlash: true, images: { unoptimized: true }, agentRules: false };
