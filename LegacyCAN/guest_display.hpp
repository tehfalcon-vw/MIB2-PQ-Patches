// Separate desktop peer for actual guest BAP writes. No startup samples.
#pragma once
#include "cluster_sim.hpp"
#include <cstdio>

struct GuestDisplay {
  cluster_sim::Harness h;
  unsigned frames=0, next=0, rendered[2]={};
  void receive(const legacy::Frame &frame, unsigned round) {
    if ((frame.id!=0x66c && frame.id!=0x67d) || frame.len<2 || frame.len>8) return;
    if (!frames++) {
      h.start(round);
      next=round;
    }
    h.feedRadio(frame);
  }
  void tick(unsigned round) {
    if (!frames || round<next) return;
    h.step(10);
    next=round+10;
    for (unsigned i=0;i<2;i++) {
      const auto &page=h.sim.channel(static_cast<cluster_sim::ChannelId>(i));
      if (page.drawsCommitted==rendered[i]) continue;
      rendered[i]=page.drawsCommitted;
      fprintf(stderr,"Guest BAP display page=%u round=%u draws=%u texts=%zu rects=%zu errors=%u\n",
              i,round,rendered[i],page.texts.size(),page.rects.size(),page.protocolErrors);
    }
  }
};
