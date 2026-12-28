FROM golang:1.26.8 AS build
WORKDIR /src
COPY go.mod go.sum ./
RUN go mod download
COPY cmd cmd
COPY internal internal
RUN CGO_ENABLED=0 go build -trimpath -o /server ./cmd/server
FROM debian:bookworm-slim
COPY --from=build /server /usr/local/bin/blueraven
USER 10001:10001
ENTRYPOINT ["/usr/local/bin/blueraven"]
