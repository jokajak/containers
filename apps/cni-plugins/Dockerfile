FROM public.ecr.aws/docker/library/alpine:3.19.1

# Must match apps/cni-plugins/metadata.yaml; checked by .github/scripts/apps.py.
ARG VERSION=1.6.2
ARG TARGETARCH

USER root
ADD https://github.com/containernetworking/plugins/releases/download/v${VERSION}/cni-plugins-linux-${TARGETARCH}-v${VERSION}.tgz /
RUN mkdir /plugins && \
  tar -zxvf /*.tgz -C /plugins && \
  rm /*.tgz
CMD cp /plugins/* /host/opt/cni/bin
