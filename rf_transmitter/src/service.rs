use std::{
    sync::{mpsc, Arc},
    thread::{self, JoinHandle},
};

#[cfg(feature = "mqtt")]
use tokio::sync::broadcast;
use tokio::sync::oneshot;

use crate::{
    plugs::{Command, PlugStatus, Plugs},
    transmitter::Transmitter,
};

#[derive(Debug, PartialEq, Eq)]
pub(crate) enum CommandError {
    UnknownPlug,
    Unsupported(Command),
    QueueFull,
    Unavailable,
    TransmissionFailed,
}

struct QueuedCommand {
    key: String,
    command: Command,
    reply: Option<oneshot::Sender<Result<PlugStatus, CommandError>>>,
}

struct Shared {
    plugs: Plugs,
    #[cfg(feature = "mqtt")]
    changes: broadcast::Sender<String>,
}

#[derive(Clone)]
pub struct Service {
    shared: Arc<Shared>,
    queue: mpsc::SyncSender<QueuedCommand>,
}

impl Service {
    pub fn start(
        plugs: Plugs,
        transmitter: Box<dyn Transmitter>,
        repeat: u32,
        queue_size: usize,
    ) -> std::io::Result<(Self, JoinHandle<()>)> {
        let shared = Arc::new(Shared {
            plugs,
            #[cfg(feature = "mqtt")]
            changes: broadcast::channel(128).0,
        });
        let (queue, commands) = mpsc::sync_channel(queue_size);
        let worker_state = Arc::clone(&shared);
        let worker = thread::Builder::new()
            .name("rf-transmitter".into())
            .spawn(move || run_transmitter(commands, worker_state, transmitter, repeat))?;
        Ok((Self { shared, queue }, worker))
    }

    pub(crate) fn plugs(&self) -> &Plugs {
        &self.shared.plugs
    }

    #[cfg(feature = "mqtt")]
    pub(crate) fn changes(&self) -> broadcast::Receiver<String> {
        self.shared.changes.subscribe()
    }

    pub(crate) async fn send(
        &self,
        key: String,
        command: Command,
    ) -> Result<PlugStatus, CommandError> {
        let (reply, result) = oneshot::channel();
        self.submit(QueuedCommand {
            key,
            command,
            reply: Some(reply),
        })?;
        result.await.map_err(|_| CommandError::Unavailable)?
    }

    #[cfg(feature = "mqtt")]
    pub(crate) fn enqueue(&self, key: String, command: Command) -> Result<(), CommandError> {
        self.submit(QueuedCommand {
            key,
            command,
            reply: None,
        })
    }

    fn submit(&self, request: QueuedCommand) -> Result<(), CommandError> {
        let plug = self
            .plugs()
            .get(&request.key)
            .ok_or(CommandError::UnknownPlug)?;
        if !plug.commands.contains_key(&request.command) {
            return Err(CommandError::Unsupported(request.command));
        }
        self.queue.try_send(request).map_err(|error| match error {
            mpsc::TrySendError::Full(_) => CommandError::QueueFull,
            mpsc::TrySendError::Disconnected(_) => CommandError::Unavailable,
        })
    }
}

fn run_transmitter(
    commands: mpsc::Receiver<QueuedCommand>,
    shared: Arc<Shared>,
    mut transmitter: Box<dyn Transmitter>,
    repeat: u32,
) {
    for QueuedCommand {
        key,
        command,
        reply,
    } in commands
    {
        if reply.as_ref().is_some_and(oneshot::Sender::is_closed) {
            continue;
        }
        // The address and command were validated against this immutable catalogue.
        let plug = &shared.plugs[&key];
        let pulses = &plug.commands[&command];
        tracing::info!(path = plug.path, %command, "Transmitting");
        let result = match transmitter.transmit(pulses, plug.idle_high, repeat) {
            Ok(()) => {
                let status = plug.record_sent(command);
                #[cfg(feature = "mqtt")]
                let _ = shared.changes.send(key);
                Ok(status)
            }
            Err(error) => {
                tracing::error!(path = plug.path, %command, %error, "RF transmission failed");
                Err(CommandError::TransmissionFailed)
            }
        };
        if let Some(reply) = reply {
            let _ = reply.send(result);
        }
    }
}

#[cfg(all(test, feature = "mqtt"))]
mod tests {
    use std::{future, path::Path, time::Duration};

    use super::*;
    use crate::{
        http,
        plugs::{load_plugs, Pulse, State},
    };

    struct GateFirstReplay {
        started: Option<oneshot::Sender<()>>,
        resume: mpsc::Receiver<()>,
    }

    impl Transmitter for GateFirstReplay {
        fn transmit(&mut self, _: &[Pulse], _: bool, _: u32) -> anyhow::Result<()> {
            if let Some(started) = self.started.take() {
                let _ = started.send(());
                self.resume.recv_timeout(Duration::from_secs(5))?;
            }
            Ok(())
        }
    }

    #[tokio::test]
    async fn http_and_mqtt_share_one_bounded_queue() {
        use axum::{
            body::{to_bytes, Body},
            http::{Request, StatusCode},
        };
        use tokio::time::timeout;
        use tower::ServiceExt;

        let (started, active) = oneshot::channel();
        let (resume, gate) = mpsc::channel();
        let (service, worker) = Service::start(
            load_plugs(Path::new("plug_codes")).unwrap(),
            Box::new(GateFirstReplay {
                started: Some(started),
                resume: gate,
            }),
            1,
            3,
        )
        .unwrap();
        let a = "/plugs/easyoneasyoff/a/10000";
        let b = "/plugs/easyoneasyoff/b/10000";
        let c = "/plugs/easyoneasyoff/c/10000";
        let d = "/plugs/easyoneasyoff/d/10000";
        let mut changes = service.changes();

        service.enqueue(a.into(), Command::On).unwrap();
        timeout(Duration::from_secs(2), active)
            .await
            .unwrap()
            .unwrap();
        let mut http_send = Box::pin(service.send(b.into(), Command::Off));
        let mut abandoned = Box::pin(service.send(c.into(), Command::On));
        for request in [&mut http_send, &mut abandoned] {
            tokio::select! {
                biased;
                result = request => panic!("queued command completed early: {result:?}"),
                () = future::ready(()) => {}
            }
        }
        drop(abandoned);
        service.enqueue(d.into(), Command::On).unwrap();

        let response = timeout(
            Duration::from_secs(2),
            http::router(service.clone()).oneshot(
                Request::post(c)
                    .header("content-type", "application/json")
                    .body(Body::from(r#"{"state":"On"}"#))
                    .unwrap(),
            ),
        )
        .await
        .unwrap()
        .unwrap();
        assert_eq!(response.status(), StatusCode::SERVICE_UNAVAILABLE);
        let body = to_bytes(response.into_body(), 1024).await.unwrap();
        assert_eq!(
            serde_json::from_slice::<serde_json::Value>(&body).unwrap(),
            serde_json::json!({"detail": "RF transmitter queue is full"})
        );
        assert_eq!(
            service.enqueue(c.into(), Command::On),
            Err(CommandError::QueueFull)
        );

        resume.send(()).unwrap();
        assert_eq!(http_send.as_mut().await.unwrap().maybe_state, State::Off);
        drop(http_send);
        for address in [a, b, d] {
            assert_eq!(
                timeout(Duration::from_secs(2), changes.recv())
                    .await
                    .unwrap()
                    .unwrap(),
                address
            );
        }
        assert_eq!(service.plugs()[c].status().maybe_state, State::Unknown);
        drop(service);
        worker.join().unwrap();
    }
}
