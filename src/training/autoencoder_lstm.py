import torch
import torch.nn as nn


class LSTMAutoencoder(nn.Module):
    def __init__(self, input_dim=1440, hidden_dim=128, latent_dim=64, num_layers=2):
        super(LSTMAutoencoder, self).__init__()

        self.input_dim  = input_dim
        self.hidden_dim = hidden_dim
        self.latent_dim = latent_dim
        self.num_layers = num_layers

        # ✅ FIX : dropout seulement si num_layers > 1
        dropout = 0.2 if num_layers > 1 else 0.0

        # ── ENCODER
        self.encoder_lstm = nn.LSTM(
            input_size=1,
            hidden_size=hidden_dim,
            num_layers=num_layers,
            batch_first=True,
            dropout=dropout        # ✅ variable, plus de UserWarning
        )
        self.encoder_fc = nn.Sequential(
            nn.Linear(hidden_dim, 128),
            nn.BatchNorm1d(128),   # ✅ stabilise l'entraînement
            nn.ReLU(),
            nn.Dropout(0.1),
            nn.Linear(128, latent_dim)
        )

        # ── DECODER
        self.decoder_fc = nn.Sequential(
            nn.Linear(latent_dim, 128),
            nn.BatchNorm1d(128),   # ✅ stabilise l'entraînement
            nn.ReLU(),
            nn.Dropout(0.1),
            nn.Linear(128, hidden_dim)
        )
        self.decoder_lstm = nn.LSTM(
            input_size=hidden_dim,
            hidden_size=hidden_dim,
            num_layers=num_layers,
            batch_first=True,
            dropout=dropout        # ✅ variable, plus de UserWarning
        )
        self.output_fc = nn.Linear(hidden_dim, 1)
        self.sigmoid   = nn.Sigmoid()

    def forward(self, x):
        # ── ENCODE
        x_seq         = x.unsqueeze(2)
        enc_out, _    = self.encoder_lstm(x_seq)
        last_hidden   = enc_out[:, -1, :]
        latent        = self.encoder_fc(last_hidden)

        # ── DECODE
        dec_input     = self.decoder_fc(latent)
        dec_input_seq = dec_input.unsqueeze(1).repeat(1, self.input_dim, 1)
        dec_out, _    = self.decoder_lstm(dec_input_seq)
        output        = self.output_fc(dec_out).squeeze(2)
        return self.sigmoid(output)

    def encode(self, x):
        x_seq       = x.unsqueeze(2)
        enc_out, _  = self.encoder_lstm(x_seq)
        last_hidden = enc_out[:, -1, :]
        return self.encoder_fc(last_hidden)


if __name__ == "__main__":
    model  = LSTMAutoencoder(input_dim=1440, hidden_dim=128, latent_dim=64, num_layers=2)
    x      = torch.randn(4, 1440)
    output = model(x)
    total  = sum(p.numel() for p in model.parameters())
    print(f"Input  : {x.shape}")
    print(f"Output : {output.shape}")
    print(f"Params : {total:,}")
    print("✅ Improved LSTM Autoencoder OK!")